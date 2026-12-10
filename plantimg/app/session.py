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

import copy
import datetime
import functools
import math
import os
import threading
import warnings

from . import engine
from .jobs import JobError, JobQueue, Superseded, is_memory_error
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
    "notice_kind",
    "DPI_MIN",
    "DPI_MAX",
    "MM_PER_PX_MIN",
    "MM_PER_PX_MAX",
    "SCALE_RANGE_TEXT",
    "EXPORT_ADVICE",
    "EXPORT_ADVICE_MORE",
]

HISTORY_LIMIT = 100               # 사진마다 되돌리기 기록 단계 수(계획 4장)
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
}
# 화면에 보내는 길이·폭 정의(SG 3단계, 2026-12-10). 'SG' 정의와 SG 열은 화면 단계(Phase 4 검증 뒤 따로 함)에서
# 화면에 넣습니다. 그때까지 화면 API(/api/state 의 recipe, /result)는 지금과 같이 세 정의만 보내고, 표의 열도
# sheet1_columns 의 기본(sg=False, SG 열 없음) 그대로입니다. SG 열은 내보낸 결과 파일에만 있습니다(engine 의 결과에
# 'sg_rows' 가 있으면 export_results 가 넣습니다). 레시피의 기본 정의가 'SG' 이면 화면은 첫 정의(Feret)로 보입니다.
SCREEN_DEFINITIONS = tuple(d for d in engine.DEFINITIONS if d != engine.SG_DEFINITION)
# 화면 API 가 받는 설정 이름(SG 재수정 Q-03, 2026-12-10). 까락·지경 제거 두 설정(thin_iterations, thin_kernel)은
# 화면 단계에서 화면에 넣을지 정합니다. 그때까지 화면 API 는 SG 2단계 앞(바탕 3bf6b07)과 같이 두 키를 함께
# '모르는 설정 이름'(bad_settings, 400)으로 거절하고, /api/state 의 setting_keys 에도 넣지 않습니다. 레시피 파일에
# 적은 까락·지경 제거 설정은 그대로 분석에 쓰입니다(엔진이 레시피 설정에서 읽음).
THIN_SETTING_KEYS = ("thin_iterations", "thin_kernel")
SCREEN_SETTING_KEYS = tuple(k for k in engine.SETTING_KEYS if k not in THIN_SETTING_KEYS)

# 정의 묶음 안에서 열이 맡는 자리(화면의 '길이', '폭', '장폭비' 열)
_ROLES = {"Feret": "length", "MinFeret": "width", "AR_Feret": "ratio",
          "Major": "length", "Minor": "width", "AR": "ratio",
          "RectL": "length", "RectW": "width", "AR_Rect": "ratio"}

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
    "bad_threshold": ("임계값 방법이나 값이 맞지 않습니다.", "Otsu, Triangle, 수동 값 가운데 하나를 골라 주십시오."),
    "bad_manual_value": ("수동 임계값이 맞지 않습니다.", "0 이상의 숫자를 넣어 주십시오."),
    "bad_settings": ("분리 설정 값이 맞지 않습니다.", "설정을 다시 확인해 주십시오."),
    # 검증 U-10: 어느 칸의 값이 틀렸는지와 넣을 수 있는 값을 적습니다.
    "bad_min_area": ("최소 면적 값이 맞지 않습니다.", "0 이상의 숫자를 넣어 주십시오."),
    "min_area_needs_scale": ("축척이 없어 최소 면적을 mm²로 쓸 수 없습니다.", "축척을 정하거나 최소 면적을 px로 넣어 주십시오."),
    "unknown_export": ("이 내보내기 기록을 찾지 못했습니다.", "다시 내보낸 뒤 폴더 열기를 눌러 주십시오."),
    "empty_text": (EMPTY_TEXT_MESSAGE, EMPTY_TEXT_ADVICE),
    "bad_paths": ("경로 목록을 읽지 못했습니다.", "파일이나 폴더 경로를 붙여 넣어 주십시오."),
    "stale_left_out": ("설정이나 축척이 바뀌어 다시 분석해야 합니다.", "이 사진을 다시 분석한 뒤 내보내 주십시오."),
    "not_analyzed_left_out": ("아직 분석하지 않았습니다.", "이 사진을 분석한 뒤 내보내 주십시오."),
    "no_images": ("내보낼 사진이 없습니다.", "사진을 분석한 뒤 내보내 주십시오."),
    "busy_left_out": ("분석이 끝나지 않았습니다.", "분석이 끝난 뒤 내보내 주십시오."),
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
                "error": dict(self.error) if self.error else None}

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

    def _check_idle(self, img):
        if img.pending is not None:
            raise _err("busy", 409, extra={"state": self._info(img)})

    def _is_current(self, img):
        return self._cache is not None and self._cache["id"] == img.id

    def _recipe_view(self):
        r = self.recipe
        return {"id": r.get("id"), "name": r["name"], "engine_recipe": self.engine_recipe,
                "definition": self._screen_definition(), "definitions": list(SCREEN_DEFINITIONS),
                "methods": list(r["segmentation"]["methods"]), "default_method": r["segmentation"]["default_method"],
                "settings": dict(r.get("settings") or {}), "setting_keys": list(SCREEN_SETTING_KEYS),
                "defaults": dict(engine.RECIPE_DEFAULTS[self.engine_recipe]),
                "default_min_area_mm2": engine.DEFAULT_MIN_AREA_MM2}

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
            "settings": self._settings_view(img.settings, mm), "min_area": self._min_area_view(img.settings, mm),
            "read_notes": list(img.read_notes), "warnings": swarn + self._read_note_notices(img.read_notes),
            "history": img.history(), "analyzed": img.analysis is not None,
            "error": dict(img.error) if img.error else None, "resolution_error": img.resolution_error,
        }

    # -- 상태 보기 -------------------------------------------------------------

    def state(self):
        """GET /api/state: 열린 사진 목록, 지금 사진, 레시피, 마지막 내보내기."""
        with self.lock:
            return {
                "app": {"program": "plantimg", "name": "식물 영상 분석기", "version": engine.VERSION},
                "recipe": self._recipe_view(),
                "images": [img.brief(self.current_id) for img in self.images.values()],
                "current": self.current_id,
                "results_dir": self.results_dir,
                "last_export": copy.deepcopy(self.last_export),
                "busy": self.jobs.busy(),
            }

    def info(self, image_id):
        """GET /api/images/<id>: 크기, 타일 단계, 축척과 출처, 설정, 판 번호, 읽기 알림, 기록 상태."""
        with self.lock:
            return self._info(self._img(image_id))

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
            img.sha256 = digest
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
                     'history', 'min_area'}
        """
        with self.lock:
            img = self._img(image_id)
            self._check_version(img, body.get("base_version"))
            new = build_scale(body, img.file_info)
            pend = img.pending
            settings = copy.deepcopy(pend["settings"] if pend else img.settings)
            self._validate_settings(settings, new["mm_per_px"], overflow_code="bad_scale")
            # 응답에 쓸 값을 상태를 바꾸기 전에 셉니다(바꾼 뒤에 실패해 상태가 깨진 채 남지 않게, 검증 V4-08)
            min_area = self._min_area_view(settings, new["mm_per_px"])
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
                    "warnings": warnings_out, "job_id": job_id, "history": img.history(), "min_area": min_area}

    def apply_scale_to_folder(self, image_id, base_version=None):
        """POST /api/images/<id>/scale/apply-folder: 이 사진의 축척을 같은 폴더의 다른 열린 사진에 적용합니다.

        base_version(이 사진의 판 번호)은 다른 편집 요청과 같이 꼭 있어야 합니다. 없거나 정수가 아니면
        SessionError(400, 'no_version'), 다르면 409 'version_conflict' 입니다(검증 SEC-09).
        사진마다 기록('축척 바꾸기(같은 폴더에 적용)')에 넣습니다. 이미 분석한 사진은 '다시 분석 필요'(stale)가 됩니다.
        돌려주는 값: {'applied': 적용한 장 수, 'needs_reanalysis': 다시 분석이 필요한 장 수, 'images': [사진 요약],
                     'skipped': [{'id', 'name', 'code', 'reason', 'advice'}]}
        """
        with self.lock:
            src = self._img(image_id)
            self._check_version(src, base_version)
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
                before = t.snapshot()
                t.scale = new
                self._push(t, {"kind": "scale", "text": "축척 바꾸기(같은 폴더에 적용)", "before": before,
                               "after": t.snapshot()})
                t.version += 1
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
            if key not in SCREEN_SETTING_KEYS:          # 까락·지경 제거 두 키도 여기서 함께 거절(Q-03)
                raise _err("bad_settings", detail="모르는 설정 이름: %r" % (key,))
            if key in ("split", "fill", "exclude_edges"):
                if not isinstance(value, bool):
                    raise _err("bad_settings", detail="%s: %r" % (key, value))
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

        method 는 레시피의 segmentation.methods('otsu', 'triangle', 'manual'), settings 는 SCREEN_SETTING_KEYS 의
        일부(split, fill, exclude_edges: bool, min_area_px·min_area_mm2: 0 이상의 수 또는 null. 엔진 규칙 그대로).
        까락·지경 제거(thin_iterations, thin_kernel)는 화면 단계 전까지 '모르는 설정 이름'으로 거절합니다(Q-03).
        method·settings 를 빼면 지금 값(기다리는 분석이 있으면 그 요청의 값)을 씁니다. settings 는 보낸 키만 지금 값
        위에 덮어쓰고, 빠진 키는 지금 값 그대로입니다. 최소 면적은 두 키 가운데 하나를 보내면 그 값만 씁니다
        (다른 단위의 지금 값은 지움). 값(null 포함)의 뜻은 엔진 resolve_settings 규칙 그대로입니다.
        'reset_settings': true 를 함께 보내면 레시피 기본값에서 시작합니다(settings 를 보내면 그 위에 덮어씀).
        기다리는 분석이 있으면 그것을 밀어냅니다(마지막 것만 계산).
        돌려주는 값: {'job_id', 'image_id', 'version', 'warnings'(남은 메모리가 모자라 보이면 '주의' 하나)}
        """
        with self.lock:
            img = self._img(image_id)
            self._check_version(img, body.get("base_version"))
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
            job_id = self._submit_analysis(img, kind, scale, settings)
            return {"job_id": job_id, "image_id": img.id, "version": img.version,
                    "warnings": self._memory_warnings(img)}

    def _submit_analysis(self, img, kind, scale, settings):
        """잠금 안에서 부릅니다. 기다리는 분석이 있으면 이 작업이 밀어냅니다."""
        holder = {}
        job_id = self.jobs.submit("analyze", lambda report: self._analysis_work(img.id, holder["id"], report),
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

    def _analysis_work(self, image_id, job_id, report):
        with self.lock:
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
            img.pending = None
            if pend["kind"] == "scale":
                text = "축척 바꾸기"
            else:
                text = "다시 분석" if before["analysis"] is not None else "분석"
            self._push(img, {"kind": pend["kind"], "text": text, "before": before, "after": img.snapshot()})
            img.version += 1
            # 새 라벨(int32, 픽셀당 4바이트)은 캐시(_cache['labels'])에 두지 않습니다. 읽는 곳이 없고, 내보낼 때는
            # 압축본에서 사진마다 한 번씩 풀어 쓰므로 두면 같은 라벨이 두 벌이 됩니다(검증 R-05).
            return {"image_id": img.id, "version": img.version, "status": img.status(),
                    "n_rows": len(res["rows"]), "released": released,
                    "notice": RELEASED_NOTICE % len(released) if released else "",
                    "kept_exclusions": bool(same and img.user_excluded), "history": img.history()}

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
        with self.lock:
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

    def _screen_definition(self):
        """화면에 보내는 기본 정의: 레시피의 기본 정의. 화면에 아직 없는 정의('SG')이면 SCREEN_DEFINITIONS 의 첫 것."""
        d = self.recipe["definition"]
        return d if d in SCREEN_DEFINITIONS else SCREEN_DEFINITIONS[0]

    def _columns(self, unit):
        """화면 표의 열 정의(세 정의 모두). 순서는 결과 파일의 시트 1 과 같습니다(레시피 기본 정의 먼저).
        SG 열은 넣지 않습니다(화면 단계 전까지. SCREEN_DEFINITIONS 참고)."""
        cols = []
        for c in engine.sheet1_columns(unit, self._screen_definition()):
            if c["id"] in ("image", "Label"):
                continue
            ratio = c.get("ratio")
            cols.append({
                "key": c["id"], "name": SCREEN_NAMES.get(c["id"], c["id"]), "unit": c["unit"] or "",
                "imagej": c["imagej"], "digits": 0 if (c["kind"] == "area" and unit == "px") else 3,
                "group": c["group"], "role": _ROLES.get(c["id"]), "kind": c["kind"], "file_name": c["name"],
                "engine_key": c["key"], "ratio_of": list(ratio) if ratio else None,
            })
        return cols

    @staticmethod
    def _row_values(cols, row):
        """엔진 행 하나 → {열 key: 값}. 잰 값 그대로이고, 장폭비_Feret·장폭비_사각형만 이 표의 두 값으로 나눕니다
        (plantimg.export 와 같은 계산). 유한하지 않은 값은 None(JSON null)입니다."""
        values = {}
        for c in cols:
            if c["engine_key"] is not None:
                values[c["key"]] = _finite(row.get(c["engine_key"]))
            else:
                num, den = values.get(c["ratio_of"][0]), values.get(c["ratio_of"][1])
                values[c["key"]] = _finite(num / den) if (num is not None and den is not None and den != 0.0) else None
        return values

    def _summary(self, img, cols=None, values=None):
        arch = img.archives[img.analysis]
        res = arch["result"]
        cols = cols if cols is not None else self._columns(res["unit"])
        if values is None:
            values = {int(r["Label"]): self._row_values(cols, r) for r in res["rows"]}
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
            "means": means, "unit": res["unit"], "definition": self._screen_definition(),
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
        """
        with self.lock:
            img = self._img(image_id)
            if img.analysis is None:
                raise _err("not_analyzed", 404)
            arch = img.archives[img.analysis]
            res = arch["result"]
            cols = self._columns(res["unit"])
            flags = {int(o["label"]): list(o.get("flags") or []) for o in res.get("objects") or []}
            geom = {g["label"]: g for g in arch["geometry"]}
            values = {}
            rows = []
            for r in res["rows"]:
                label = int(r["Label"])
                v = self._row_values(cols, r)
                values[label] = v
                f = flags.get(label, [])
                mark = "?" if "split_suspect" in f else ("!" if ("split" in f or "edge" in f) else "")
                g = geom.get(label, {})
                rows.append({"label": label, "values": v, "flags": f, "mark": mark,
                             "user_excluded": label in img.user_excluded,
                             "bbox": g.get("bbox"), "anchor": g.get("anchor"), "area_px": g.get("area_px")})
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
                "definition": self._screen_definition(), "definitions": list(SCREEN_DEFINITIONS),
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

    def request_export(self, image_ids=None):
        """POST /api/export: 분석한 사진 모두(또는 image_ids)를 결과 폴더 하나로 내보내는 작업(결정 P4-5).

        '다시 분석 필요'(stale)·분석 중인 사진은 넣지 않고 left_out 에 적습니다. image_ids 를 주면 그 가운데 분석하지
        않은 사진도 left_out 에 적습니다. 넣을 사진이 없으면 SessionError(400, 'no_images', left_out 함께).
        돌려주는 값: {'job_id', 'image_ids', 'left_out': [{'id', 'name', 'status', 'reason', 'advice'}]}
        작업 결과: {'export_id', 'folder', 'folder_name', 'files', 'n_rows', 'images', 'exported_at', 'left_out'}
        같은 기록이 GET /api/state 의 'last_export' 에도 남습니다('left_out' 포함, 검증 R1-03).
        막는 경우(단위 섞임, 같은 이름, 원본이 바뀜 등)는 작업 오류로 plantimg.export.ExportError 의 code·message·advice
        를 보냅니다. 다만 화면에서 할 수 없는 권고는 EXPORT_ADVICE 의 글로 바꿉니다('out_in_source'). 화면에서만 할 수
        있는 다른 길이 있으면 EXPORT_ADVICE_MORE 의 한 문장을 권고 뒤에 덧붙입니다('unit_mixed': 목록에서 빼기).
        'same_name' 이면 작업 오류에 'folders': [{'folder', 'image_ids', 'names'}](내보내려던 사진의 폴더별 묶음)를
        더합니다. 화면은 이것으로 폴더마다 image_ids 를 보내 한 폴더씩 내보낼 수 있습니다.
        """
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
            job_id = self.jobs.submit("export", lambda report: self._export_work(items, left_out, report),
                                      steps=2 * len(items) + 4)
            return {"job_id": job_id, "image_ids": [img.id for img in chosen], "left_out": left_out}

    def _export_item(self, img):
        arch = img.archives[img.analysis]
        return {"id": img.id, "path": img.path, "sha256": img.sha256, "name": img.name, "folder": img.folder,
                "size_bytes": img.size_bytes, "user_excluded": sorted(img.user_excluded),
                "scale": copy.deepcopy(arch["scale"]), "read_notes": list(img.read_notes),
                "analyzed_at": arch["analyzed_at"], "result": dict(arch["result"]), "packed": arch["packed"],
                "shape": arch["shape"], "folder_key": img.folder_key,
                "rgb": self._cache["rgb"] if self._is_current(img) else None}

    def _export_work(self, items, left_out, report):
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

        try:
            out = engine.export_results(images, self.results_dir, recipe_name=self.recipe["name"],
                                        definition=self.recipe["definition"], app_info=self.app_info,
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
                      "left_out": copy.deepcopy(left_out)}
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
