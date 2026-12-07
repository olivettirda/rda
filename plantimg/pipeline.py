"""코어 흐름을 한 순서로 묶은 함수(docs/SPEC.md 3장, 5.3, 5.4, 10장, 11장).

화면(Phase 4)과 일괄 처리(Phase 7)가 같은 순서를 쓰도록, 물체 분리 뒤의 처리 순서를 이 파일
한 곳에 고정합니다.

공개 함수
- separate_objects(mask, recipe='종자', settings=None, mm_per_px=None)
      물체 마스크 → 최종 물체 라벨 영상(잡티 제거·붙은 물체 분리·구멍 처리·가장자리 제외·크기 거르기).
- analyze_image(rgb, samples=None, auto=None, mm_per_px=None, recipe='종자', settings=None, ...)
      사진 한 장 → 분류(표본색 또는 자동 임계값) → separate_objects → 계측 → 색 범주 비율·평균 색.
- RECIPE_DEFAULTS : 레시피별 기본 설정(SPEC 5.3 표).

기본 순서와 그 뜻
    ImageJ 에서 'Binary > Watershed 뒤에 Analyze Particles' 를 하는 것과 같은 뜻을 따릅니다
    (SPEC 4장: 기본 정의는 ImageJ Analyze Particles, 5.3: Exclude on edges). 곧 분리를 먼저 하고,
    가장자리 제외·구멍 메우기·크기 거르기는 '최종 물체마다' 적용합니다.
    1) 잡티 제거: 입력 마스크의 8-연결 조각 가운데 최소 면적보다 작은 것을 먼저 뺍니다.
       따로 떨어진 조각이라 다른 물체의 분리에는 영향이 없습니다(빠르게 하려는 것입니다).
       뺀 잡티 자리는 배경이 되므로, 구멍 안에 든 잡티는 그 구멍의 일부가 됩니다.
    2) 분리가 켜져 있으면 split_touching_info(구멍을 메우지 않은 마스크), 꺼져 있으면 8-연결 번호 붙이기.
    3) 구멍 처리: 1) 뒤 마스크의 구멍(영상 테두리와 4-연결로 이어지지 않은 배경 조각)마다, 그 구멍에
       8-이웃으로 맞닿은 물체 픽셀의 라벨을 봅니다. 라벨이 하나뿐이면 그 물체의 구멍(반사광 자국 등)이고,
       둘 이상이면 물체 사이에 갇힌 틈이거나 안에 든 다른 물체를 둘러싼 공간입니다. 구멍 메우기가
       켜져 있으면 '라벨 하나뿐인 구멍'만 그 라벨로 채웁니다. 분리선 픽셀(원래 물체였다가 0 이 된 곳)은
       구멍이 아니므로 그대로 0 이고, 라벨을 셀 때도 넣지 않습니다.
    4) 가장자리 제외가 켜져 있으면 영상 테두리에 닿은 최종 물체를 뺍니다.
    5) 최소 면적: 3) 뒤의 넓이가 최소 면적보다 작은 최종 물체를 뺍니다(분리로 생긴 작은 조각 포함).
    6) 남은 물체에 래스터 순서(measure.label_objects 와 같은 규칙: 맨 윗줄, 그 줄의 가장 왼쪽 픽셀)로
       1 부터 다시 번호를 붙입니다. 서로 다른 라벨은 8-이웃으로 맞닿지 않으므로(분리선이 있음)
       measure_labels(labels) 와 measure_objects(labels > 0) 의 순서와 값이 같습니다.

segment.postprocess 와의 관계(중요)
    붙은 물체 분리를 할 때는 segment.postprocess 를 먼저 부르지 말고 이 흐름을 쓰십시오.
    postprocess 는 마스크 전체에 '구멍 메우기 → 잡티 제거 → 가장자리 제외' 를 한 뒤 분리에 넘기므로
    다음 문제가 생깁니다(검증 보고).
    - I-01: 서로 맞닿은 세 알 사이에 갇힌 배경까지 '구멍'으로 메워져, 분리가 두 알을 한 물체로 남깁니다.
    - G-01: 스캔 네 변에 밝은 띠가 있으면 띠 안쪽 전체가 '구멍'으로 메워져 띠와 한 덩어리가 되고,
      그 덩어리가 가장자리 물체로 빠져 물체가 0개가 됩니다.
    - O-01: 가장자리 제외를 분리 앞에 하면 테두리에 닿은 낟알과 맞닿은 안쪽 낟알까지 함께 빠집니다
      (ImageJ 의 Watershed 뒤 Analyze Particles 와 다른 결과).
    - O-02: 잡티 제거가 분리 앞에서만 적용되어, 분리로 생긴 최소 면적 미만 조각이 결과에 남습니다.
    분리를 하지 않을 때도 이 흐름은 postprocess 와 같거나(대부분의 영상) 위 G-01, 고리 안 물체의
    경우에 더 맞는 결과를 냅니다. postprocess 는 지우지 않고 그대로 둡니다.

ImageJ 와 일부러 다르게 한 곳
    - ImageJ 의 'Include holes' 는 물체 윤곽(다각형) 안 전체를 물체로 칩니다. 그래서 고리 안에 든 다른
      물체도 바깥 물체에 들어가고, 가장자리로 빠진 물체의 구멍 안에 든 물체도 함께 지워집니다
      (ij/plugin/filter/ParticleAnalyzer.java 의 analyzeParticle: ip.fill(mask)). 여기서는 라벨이
      하나뿐인 구멍만 채우므로, 안에 든 물체는 따로 세고 바깥 물체의 넓이에 넣지 않습니다.
      구멍 메우기를 끄면 ImageJ 의 기본(Include holes 꺼짐)과 같은 뜻입니다.
    - 분리선은 ImageJ 처럼 배경(0)으로 남습니다. 분리로 생긴 작은 조각을 5) 에서 빼도 그 사이의 선
      픽셀은 옆 물체에 돌려주지 않습니다.

알아 둘 것
    - 1) 은 조각의 픽셀 수로 판정합니다. 픽셀 수는 최소 면적보다 작지만 구멍까지 치면 넘는 가는 고리
      모양 조각(예: 픽셀 40개로 구멍 100 px 을 둘러싼 고리, 최소 면적 50 px)도 1) 에서 빠집니다.
    - 분리를 켜면 메우지 않은 구멍이 거리 지도에 들어갑니다. 반사광 구멍이 하나 있는 낟알 300개를
      메우지 않고 분리에 넣었을 때 잘못 나뉜 것은 0개였습니다(1차 검증 hole_split.py). 9900 × 14000 합성
      스캔(구멍 난 낟알 83개)에서도 낟알 수는 정답과 같았습니다. 구멍이 분리선 너머 두 물체에 맞닿으면
      메우지 않고, 분리선과 한 물체에만 맞닿으면 그 물체로 채웁니다.
    - 결과 수치는 잰 그대로입니다. 보정·평활·추정을 하지 않습니다.
"""

import math
import numbers
import time

import cv2
import numpy as np
from scipy import ndimage

from . import __version__
from .measure import measure_labels
from .ratio import category_ratios, mean_color
from .segment import classify_by_samples, mask_from_labels, segment_auto
from .split import split_touching_info

__all__ = [
    "RECIPE_DEFAULTS",
    "SETTING_KEYS",
    "resolve_settings",
    "separate_objects",
    "analyze_image",
]

# ---------------------------------------------------------------------------
# 레시피 기본값(SPEC 5.3 표)
# ---------------------------------------------------------------------------

# 최소 면적의 기본값(px). segment.POSTPROCESS_DEFAULTS 의 50 px 을 그대로 둡니다. 해상도에 맞춘
# 기본값(mm² 기준)은 사용자 결정 사항(SG-01)이라 아직 정하지 않았습니다.
_DEFAULT_MIN_AREA_PX = 50

# 값은 segment.POSTPROCESS_DEFAULTS(min_area, fill, exclude_edges) 와 segment.SPLIT_TOUCHING_DEFAULTS
# 를 합친 것과 같습니다(단위 시험에서 확인합니다). 다른 점은 값이 아니라 뜻입니다.
# - 이름: min_area → min_area_px(단위를 밝힘), 그리고 min_area_mm2 를 더했습니다.
# - 적용 순서: postprocess 는 마스크 전체에 적용하고, 여기서는 분리 뒤 '최종 물체마다' 적용합니다.
# - fill: postprocess 는 모든 구멍을 메우고, 여기서는 라벨이 하나뿐인 구멍만 메웁니다(I-01, G-01).
RECIPE_DEFAULTS = {
    "종자": {
        "split": False,             # 붙은 물체 분리: 선택(기본 끔. SPEC 2장 '떨어뜨려 놓음'이 기본)
        "fill": True,               # 구멍 메우기: 켬
        "exclude_edges": True,      # 가장자리 물체 제외: 켬
        "min_area_px": _DEFAULT_MIN_AREA_PX,    # 잡티 제거: 켬
        "min_area_mm2": None,
    },
    "잎": {
        "split": False,             # 끔
        "fill": False,              # 선택(기본 끔)
        "exclude_edges": False,     # 끔
        "min_area_px": _DEFAULT_MIN_AREA_PX,
        "min_area_mm2": None,
    },
    "줄기 단면": {
        "split": False,             # 끔
        "fill": False,              # 끔(속 빈 부분이 계측 대상)
        "exclude_edges": False,     # 끔
        "min_area_px": _DEFAULT_MIN_AREA_PX,
        "min_area_mm2": None,
    },
}

SETTING_KEYS = ("split", "fill", "exclude_edges", "min_area_px", "min_area_mm2")

ORDER_DESCRIPTION = [
    "잡티 제거(분리 전 8-연결 조각의 픽셀 수 < 최소 면적)",
    "붙은 물체 분리(split_touching_info) 또는 8-연결 번호 붙이기",
    "구멍 처리(4-연결 배경 구멍마다 맞닿은 라벨이 하나뿐이면 그 라벨로 채움. 메우기를 켰을 때만)",
    "가장자리 물체 제외(최종 물체가 영상 테두리에 닿으면 뺌. 켰을 때만)",
    "최소 면적(구멍 처리 뒤 최종 물체의 넓이 < 최소 면적이면 뺌)",
    "번호 다시 매기기(래스터 순서, measure.label_objects 와 같은 규칙)",
]

_ROW_CHUNK = 1 << 22            # 큰 영상을 줄 묶음으로 다룰 때 한 번에 다루는 픽셀 수
_EIGHT_OFFSETS = ((-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1))

# ---------------------------------------------------------------------------
# 설정 확인
# ---------------------------------------------------------------------------


def _check_scale(mm_per_px):
    """mm_per_px 를 확인해 float 이나 None 으로 돌려줍니다."""
    if mm_per_px is None:
        return None
    if isinstance(mm_per_px, bool) or not isinstance(mm_per_px, numbers.Real):
        raise ValueError("mm_per_px 는 0 보다 큰 수이거나 None 이어야 합니다. 받은 값: %r" % (mm_per_px,))
    value = float(mm_per_px)
    if not (math.isfinite(value) and value > 0.0):
        raise ValueError("mm_per_px 는 0 보다 큰 유한한 수여야 합니다. 받은 값: %r" % (mm_per_px,))
    return value


def _check_bool(value, key):
    if not isinstance(value, (bool, np.bool_)):
        raise ValueError("설정 '%s' 는 True 나 False 여야 합니다. 받은 값: %r" % (key, value))
    return bool(value)


def _check_area(value, key):
    if value is None:
        return None
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, numbers.Real):
        raise ValueError("설정 '%s' 는 0 이상의 수이거나 None 이어야 합니다. 받은 값: %r" % (key, value))
    v = float(value)
    if not (math.isfinite(v) and v >= 0.0):
        raise ValueError("설정 '%s' 는 0 이상의 유한한 수여야 합니다. 받은 값: %r" % (key, value))
    return int(v) if v == int(v) and isinstance(value, numbers.Integral) else v


def resolve_settings(recipe="종자", settings=None, mm_per_px=None):
    """레시피 기본값에 settings 를 덮어써서 쓸 설정 dict 를 만듭니다.

    recipe: RECIPE_DEFAULTS 의 이름('종자', '잎', '줄기 단면').
    settings: 덮어쓸 값 dict. 키는 SETTING_KEYS 가운데 일부입니다. 모르는 키는 ValueError 입니다.
        - min_area_mm2 를 주면(None 이 아니면) 레시피의 min_area_px 는 쓰지 않습니다.
          settings 에 min_area_px 와 min_area_mm2 를 둘 다 주면 ValueError 입니다.
        - min_area_mm2 는 축척(mm_per_px)이 있어야 씁니다.
        - 최소 면적 0(또는 None 둘 다)은 잡티 제거·크기 거르기를 끕니다.
    돌려주는 값: SETTING_KEYS 를 모두 가진 새 dict.
    """
    if recipe not in RECIPE_DEFAULTS:
        raise ValueError("레시피 이름 %r 을(를) 모릅니다. 쓸 수 있는 이름: %s" % (recipe, list(RECIPE_DEFAULTS)))
    cfg = dict(RECIPE_DEFAULTS[recipe])
    given = dict(settings or {})
    unknown = [k for k in given if k not in SETTING_KEYS]
    if unknown:
        raise ValueError("모르는 설정 이름 %s 이(가) 있습니다. 쓸 수 있는 이름: %s" % (unknown, list(SETTING_KEYS)))
    if given.get("min_area_mm2") is not None:
        if given.get("min_area_px") is not None:
            raise ValueError("최소 면적은 min_area_px 와 min_area_mm2 가운데 하나만 주십시오.")
        cfg["min_area_px"] = None
    elif given.get("min_area_px") is not None:
        cfg["min_area_mm2"] = None
    cfg.update(given)
    for key in ("split", "fill", "exclude_edges"):
        cfg[key] = _check_bool(cfg[key], key)
    cfg["min_area_px"] = _check_area(cfg["min_area_px"], "min_area_px")
    cfg["min_area_mm2"] = _check_area(cfg["min_area_mm2"], "min_area_mm2")
    if cfg["min_area_mm2"] is not None and cfg["min_area_px"] is not None:
        raise ValueError("최소 면적은 min_area_px 와 min_area_mm2 가운데 하나만 주십시오.")
    if cfg["min_area_mm2"] is not None and _check_scale(mm_per_px) is None:
        raise ValueError("min_area_mm2 를 쓰려면 축척(mm_per_px)이 있어야 합니다. 축척이 없으면 min_area_px 를 주십시오.")
    return cfg


def _area_ok(area_px, cfg, scale):
    """넓이(픽셀 수) 배열마다 최소 면적 이상이면 True 인 bool 배열.

    mm² 기준이면 계측과 같은 산술((A × s) × s)로 견주므로, 결과표의 면적과 판정이 어긋나지 않습니다.
    넓이가 최소 면적과 같으면 남깁니다.
    """
    area = np.asarray(area_px)
    if cfg["min_area_mm2"] is not None:
        return (area.astype(np.float64) * scale) * scale >= cfg["min_area_mm2"]
    px = cfg["min_area_px"]
    if px is None or px <= 0:
        return np.ones(area.shape, dtype=bool)
    return area >= px


def _min_area_on(cfg):
    if cfg["min_area_mm2"] is not None:
        return cfg["min_area_mm2"] > 0
    return cfg["min_area_px"] is not None and cfg["min_area_px"] > 0


# ---------------------------------------------------------------------------
# 줄 묶음 도우미(큰 영상에서 임시 배열이 커지지 않게)
# ---------------------------------------------------------------------------

def _tick(timings, name, start):
    """timings[name] 에 start 부터 지금까지의 초를 적고 지금 시각을 돌려줍니다."""
    now = time.perf_counter()
    timings[name] = now - start
    return now


def _rows_per_chunk(width):
    return max(1, _ROW_CHUNK // max(1, width))


def _apply_lut(labels, lut):
    """labels 의 번호를 lut[번호] 로 바꿉니다(제자리)."""
    step = _rows_per_chunk(labels.shape[1])
    for a in range(0, labels.shape[0], step):
        part = labels[a:a + step]
        part[...] = lut[part]


def _lut_to_bool(labels, lut):
    """lut[labels] 를 bool 영상으로 만듭니다."""
    out = np.empty(labels.shape, dtype=bool)
    step = _rows_per_chunk(labels.shape[1])
    for a in range(0, labels.shape[0], step):
        out[a:a + step] = lut[labels[a:a + step]]
    return out


def _bincount(labels, n):
    """라벨별 픽셀 수(길이 n + 1). 0 번 칸은 배경입니다."""
    counts = np.zeros(n + 1, dtype=np.int64)
    step = _rows_per_chunk(labels.shape[1])
    for a in range(0, labels.shape[0], step):
        counts += np.bincount(labels[a:a + step].ravel(), minlength=n + 1)[: n + 1]
    return counts


def _as_mask(mask):
    arr = np.asarray(mask)
    if arr.ndim != 2:
        raise ValueError("마스크는 2차원 배열이어야 합니다. 받은 배열의 모양: %s" % (arr.shape,))
    if arr.dtype != np.bool_:
        if arr.dtype.kind not in "biuf":
            raise ValueError("마스크는 bool 이나 숫자 배열이어야 합니다. 받은 자료형: %s" % (arr.dtype,))
        arr = arr != 0
    return np.ascontiguousarray(arr)


# ---------------------------------------------------------------------------
# 3) 구멍 처리
# ---------------------------------------------------------------------------

def _process_holes(labels, mask, windows, fill):
    """구멍마다 맞닿은 라벨을 세고, fill 이면 라벨이 하나뿐인 구멍을 그 라벨로 채웁니다(labels 를 고침).

    labels : int32 라벨 영상(분리선과 배경은 0).
    mask   : 잡티를 뺀 물체 마스크(bool). 구멍은 이 마스크에서 정합니다(분리선은 물체 쪽입니다).
    windows: 덩어리(8-연결 성분)마다 경계 상자 (x, y, w, h).

    덩어리가 둘러싼 구멍은 그 덩어리의 경계 상자 안쪽에 완전히 들어 있습니다(구멍에서 위·아래·
    왼쪽·오른쪽 어느 쪽으로 가도 그 덩어리를 지나야 영상 테두리에 닿으므로). 그래서 경계 상자마다
    '상자 테두리에 닿지 않은 4-연결 배경 조각'을 찾으면 그것은 영상 전체에서도 온전한 구멍이고,
    모든 구멍은 그것을 둘러싼 덩어리의 상자에서 한 번 이상 찾아집니다. 겹쳐 찾아진 구멍(고리 안 물체의
    구멍 등)은 같은 판정을 받습니다.

    돌려주는 값: {'filled': [(첫 픽셀 위치, 픽셀 수, 라벨)], 'kept': [(첫 픽셀 위치, 픽셀 수, 맞닿은 라벨 수)]}
        위치는 영상을 일렬로 폈을 때의 번호(y × 너비 + x)입니다. 같은 구멍은 한 번만 적습니다.
    """
    height, width = labels.shape
    filled = {}
    kept = {}
    for x, y, w, h in windows:
        if w < 3 or h < 3:
            continue                                   # 둘러쌀 수 없는 크기
        sub = mask[y:y + h, x:x + w]
        n_bg, bg, stats, _ = cv2.connectedComponentsWithStats(
            np.logical_not(sub).view(np.uint8), connectivity=4, ltype=cv2.CV_32S
        )
        if n_bg <= 1:
            continue
        left = stats[:, cv2.CC_STAT_LEFT]
        top = stats[:, cv2.CC_STAT_TOP]
        right = left + stats[:, cv2.CC_STAT_WIDTH]
        bottom = top + stats[:, cv2.CC_STAT_HEIGHT]
        is_hole = (left > 0) & (top > 0) & (right < w) & (bottom < h)
        is_hole[0] = False                             # 0 번은 물체 자리
        if not is_hole.any():
            continue
        sub_labels = labels[y:y + h, x:x + w]
        # 구멍 픽셀은 상자 안쪽에만 있으므로 안쪽 영역의 8-이웃만 보면 됩니다.
        centre = bg[1:-1, 1:-1]
        centre_hole = is_hole[centre]
        pair_hole = []
        pair_label = []
        for dy, dx in _EIGHT_OFFSETS:
            nb_mask = sub[1 + dy:h - 1 + dy, 1 + dx:w - 1 + dx]
            nb_label = sub_labels[1 + dy:h - 1 + dy, 1 + dx:w - 1 + dx]
            sel = centre_hole & nb_mask & (nb_label > 0)
            if sel.any():
                pair_hole.append(centre[sel])
                pair_label.append(nb_label[sel])
        hole_ids = np.flatnonzero(is_hole)
        lo = np.full(n_bg, np.iinfo(np.int32).max, dtype=np.int64)
        hi = np.zeros(n_bg, dtype=np.int64)
        if pair_hole:
            ph = np.concatenate(pair_hole)
            pl = np.concatenate(pair_label).astype(np.int64)
            np.minimum.at(lo, ph, pl)
            np.maximum.at(hi, ph, pl)
            # 서로 다른 라벨 수(둘 이상인지만 쓰지만, 기록을 위해 셉니다)
            pairs = np.unique(ph.astype(np.int64) * (int(pl.max()) + 1) + pl)
            n_distinct = np.bincount(pairs // (int(pl.max()) + 1), minlength=n_bg)
        else:
            n_distinct = np.zeros(n_bg, dtype=np.int64)
        single = is_hole & (hi > 0) & (lo == hi)
        fill_lut = np.zeros(n_bg, dtype=np.int32)
        fill_lut[single] = hi[single].astype(np.int32)
        for k in hole_ids:
            row = bg[top[k], left[k]:right[k]]
            fx = int(left[k] + np.argmax(row == k))
            key = (y + int(top[k])) * width + (x + fx)
            if key in filled or key in kept:
                continue
            if single[k]:
                filled[key] = (int(stats[k, cv2.CC_STAT_AREA]), int(hi[k]))
            else:
                kept[key] = (int(stats[k, cv2.CC_STAT_AREA]), int(n_distinct[k]))
        if fill and single.any():
            target = fill_lut[bg]
            put = target > 0
            sub_labels[put] = target[put]
    return {
        "filled": sorted((k, a, lab) for k, (a, lab) in filled.items()),
        "kept": sorted((k, a, n) for k, (a, n) in kept.items()),
    }


# ---------------------------------------------------------------------------
# 공개 함수: 물체 마스크 → 최종 물체
# ---------------------------------------------------------------------------

def _empty_result(shape, cfg, scale, recipe):
    return {
        "labels": np.zeros(shape, dtype=np.int32),
        "n_objects": 0,
        "objects": [],
        "excluded": [],
        "counts": _counts(0, 0, 0, 0, 0, {"filled": [], "kept": []}, [], cfg),
        "conditions": _conditions(recipe, cfg, scale),
        "timings_s": {},
    }


def _counts(n_specks, speck_px, n_parents, n_line_pixels, n_rejected_cuts, holes, excluded, cfg):
    return {
        "specks_removed": int(n_specks),
        "speck_px": int(speck_px),
        "n_parents": int(n_parents),
        "split_line_px": int(n_line_pixels),
        "split_rejected_cuts": int(n_rejected_cuts),
        "holes_single_label": len(holes["filled"]),
        "holes_single_label_px": int(sum(a for _, a, _ in holes["filled"])),
        "holes_filled": len(holes["filled"]) if cfg["fill"] else 0,
        "holes_filled_px": int(sum(a for _, a, _ in holes["filled"])) if cfg["fill"] else 0,
        "holes_between_objects": len(holes["kept"]),
        "holes_between_objects_px": int(sum(a for _, a, _ in holes["kept"])),
        "excluded_edge": sum(1 for e in excluded if e["reason"] == "edge"),
        "excluded_small": sum(1 for e in excluded if e["reason"] == "small"),
    }


def _conditions(recipe, cfg, scale):
    return {
        "recipe": recipe,
        "split": cfg["split"],
        "fill": cfg["fill"],
        "exclude_edges": cfg["exclude_edges"],
        "min_area_px": cfg["min_area_px"],
        "min_area_mm2": cfg["min_area_mm2"],
        "mm_per_px": scale,
        "unit": "mm" if scale is not None else "px",
        "object_connectivity": 8,
        "hole_connectivity": 4,
        "hole_rule": "맞닿은(8-이웃) 물체 라벨이 하나뿐인 구멍만 그 라벨로 채움. 분리선 픽셀은 라벨로 세지 않음",
        "edge_rule": "최종 물체의 픽셀이 영상의 네 변 가운데 하나에 있으면 가장자리 물체(ImageJ Exclude on edges 와 같은 기준)",
        "split_method": "plantimg.split.split_touching_info(ImageJ Binary > Watershed 규칙, 선 되돌리기, 끊는 선 확인)"
        if cfg["split"] else None,
        "order": list(ORDER_DESCRIPTION),
    }


def separate_objects(mask, recipe="종자", settings=None, mm_per_px=None):
    """물체 마스크에서 최종 물체 라벨 영상을 만듭니다(이 파일 첫머리의 1~6 단계 순서).

    매개변수
        mask      : 2차원 배열. 0 이 아닌 곳(True)이 물체입니다. 입력은 바꾸지 않습니다.
        recipe    : RECIPE_DEFAULTS 의 이름. 기본 '종자'.
        settings  : 레시피 값을 덮어쓸 dict(키: split, fill, exclude_edges, min_area_px, min_area_mm2).
                    resolve_settings 를 보십시오.
        mm_per_px : 축척. min_area_mm2 를 쓸 때와, 뺀 물체의 넓이를 mm² 로도 적을 때 씁니다.
                    라벨 영상 자체는 축척과 상관없습니다.

    돌려주는 값: dict
        'labels'    : int32 라벨 영상(mask 와 같은 크기). 0 = 배경(분리선 포함), 1 부터 물체.
                      번호는 래스터 순서이고 measure_labels(labels) 와 measure_objects(labels > 0) 의
                      순서·값이 같습니다.
        'n_objects' : 물체 수.
        'objects'   : 물체마다 dict 하나(번호 순서). 결과표가 아니라 화면·QA 그림의 주의 표시용입니다.
            'label'    : 물체 번호
            'area_px'  : 픽셀 수(구멍 처리 뒤. measure 의 Area 와 같은 값)
            'flags'    : 주의 표시 목록. 'split'(분리로 생긴 물체), 'edge'(테두리에 닿았지만 제외를 끔)
            'n_parts'  : 원래 덩어리가 몇 개로 나뉘었는지(1 = 안 나뉨)
            'siblings' : 같은 덩어리에서 나뉜 다른 최종 물체의 번호들
        'excluded'  : 4)·5) 에서 뺀 물체마다 dict 하나(원래 위치 순서). 1) 의 잡티는 수만 'counts' 에 적습니다.
            'reason'   : 'edge'(가장자리) 또는 'small'(최소 면적 미만). 둘 다면 먼저 적용한 'edge'
            'area_px', 'area_mm2'(축척이 없으면 None)
            'bbox'     : [x, y, 너비, 높이](픽셀)
            'centroid' : [X, Y](픽셀 좌표 평균 + 0.5, ImageJ 와 같은 약속)
            'first_pixel': [x, y](래스터 순서로 처음 만나는 픽셀. 화면에서 다시 찾을 때 씁니다)
            'touches_edge', 'split' : bool
        'counts'    : 단계별 개수(잡티 수·픽셀, 덩어리 수, 분리선 픽셀, 채운 구멍, 물체 사이에 남긴 구멍, 뺀 물체 수).
        'conditions': 쓴 설정 전부(분석 조건 기록용. JSON 으로 바로 쓸 수 있는 값만 듭니다).
        'timings_s' : 단계별 걸린 시간(초). 결과 값이 아니며 실행마다 달라집니다.
    """
    scale = _check_scale(mm_per_px)
    cfg = resolve_settings(recipe, settings, scale)
    timings = {}
    clock = time.perf_counter()
    binary = _as_mask(mask)
    height, width = binary.shape
    if binary.size == 0 or not binary.any():
        return _empty_result(binary.shape, cfg, scale, recipe)

    # 1) 잡티 제거(분리 전 8-연결 조각)
    n_cc, cc, stats, _ = cv2.connectedComponentsWithStats(
        binary.view(np.uint8), connectivity=8, ltype=cv2.CV_32S
    )
    areas = stats[:, cv2.CC_STAT_AREA]
    keep = _area_ok(areas, cfg, scale) if _min_area_on(cfg) else np.ones(n_cc, dtype=bool)
    keep[0] = False
    n_specks = int(n_cc - 1 - keep[1:].sum())
    speck_px = int(areas[1:][~keep[1:]].sum())
    windows = [tuple(int(v) for v in stats[k, :4]) for k in np.flatnonzero(keep)]
    clock = _tick(timings, "specks", clock)
    if not windows:
        out = _empty_result(binary.shape, cfg, scale, recipe)
        out["counts"]["specks_removed"] = n_specks
        out["counts"]["speck_px"] = speck_px
        return out

    # 2) 분리 또는 번호 붙이기
    info = None
    if cfg["split"]:
        mask1 = binary if n_specks == 0 else _lut_to_bool(cc, keep)
        del cc
        labels, info = split_touching_info(mask1)
        n_labels = info["n_labels"]
    else:
        if n_specks:
            lut = np.where(keep, np.arange(n_cc, dtype=np.int32), 0).astype(np.int32)
            _apply_lut(cc, lut)
            mask1 = cc > 0 if cfg["fill"] else None
        else:
            mask1 = binary
        labels = cc
        n_labels = n_cc - 1
    clock = _tick(timings, "split" if cfg["split"] else "label", clock)

    # 3) 구멍 처리
    if cfg["fill"]:
        holes = _process_holes(labels, mask1, windows, fill=True)
    else:
        holes = {"filled": [], "kept": []}
    del mask1
    clock = _tick(timings, "holes", clock)

    # 4), 5) 최종 물체마다 가장자리·최소 면적
    area = _bincount(labels, n_labels)
    slices = ndimage.find_objects(labels, max_label=n_labels)
    present = area > 0
    present[0] = False
    touches = np.zeros(n_labels + 1, dtype=bool)
    top = np.zeros(n_labels + 1, dtype=np.int64)
    first_x = np.zeros(n_labels + 1, dtype=np.int64)
    for k in np.flatnonzero(present):
        sy, sx = slices[k - 1]
        touches[k] = sy.start == 0 or sx.start == 0 or sy.stop == height or sx.stop == width
        top[k] = sy.start
        row = labels[sy.start, sx.start:sx.stop]
        first_x[k] = sx.start + int(np.argmax(row == k))
    drop_edge = present & touches if cfg["exclude_edges"] else np.zeros(n_labels + 1, dtype=bool)
    small = present & ~_area_ok(area, cfg, scale) if _min_area_on(cfg) else np.zeros(n_labels + 1, dtype=bool)
    drop_small = small & ~drop_edge
    final = present & ~drop_edge & ~drop_small

    is_split = info["is_split"] if info is not None else np.zeros(n_labels + 1, dtype=bool)
    excluded = []
    dropped = np.flatnonzero(drop_edge | drop_small)
    if dropped.size:
        order_d = np.lexsort((first_x[dropped], top[dropped]))
        for k in dropped[order_d]:
            k = int(k)
            sy, sx = slices[k - 1]
            ys, xs = np.nonzero(labels[sy, sx] == k)
            a = int(area[k])
            excluded.append({
                "reason": "edge" if drop_edge[k] else "small",
                "area_px": a,
                "area_mm2": (a * scale) * scale if scale is not None else None,
                "bbox": [int(sx.start), int(sy.start), int(sx.stop - sx.start), int(sy.stop - sy.start)],
                "centroid": [float(xs.mean() + sx.start + 0.5), float(ys.mean() + sy.start + 0.5)],
                "first_pixel": [int(first_x[k]), int(top[k])],
                "touches_edge": bool(touches[k]),
                "split": bool(is_split[k]),
            })

    clock = _tick(timings, "edge_and_size", clock)

    # 6) 래스터 순서로 다시 번호 붙이기
    kept_ids = np.flatnonzero(final)
    order = kept_ids[np.lexsort((first_x[kept_ids], top[kept_ids]))]
    lut = np.zeros(n_labels + 1, dtype=np.int32)
    lut[order] = np.arange(1, order.size + 1, dtype=np.int32)
    if not np.array_equal(lut, np.arange(n_labels + 1)):
        _apply_lut(labels, lut)

    parent = info["parent"] if info is not None else None
    objects = []
    for new, old in enumerate(order, start=1):
        old = int(old)
        flags = []
        if is_split[old]:
            flags.append("split")
        if touches[old]:
            flags.append("edge")
        siblings = []
        n_parts = 1
        if parent is not None and is_split[old]:
            n_parts = int(info["n_parts"][old])
            same = np.flatnonzero(parent == parent[old])
            siblings = sorted(int(lut[s]) for s in same if s != old and lut[s] > 0)
        objects.append({
            "label": new,
            "area_px": int(area[old]),
            "flags": flags,
            "n_parts": n_parts,
            "siblings": siblings,
        })

    counts = _counts(
        n_specks, speck_px, len(windows),
        info["n_line_pixels"] if info is not None else 0,
        info["n_rejected_cuts"] if info is not None else 0,
        holes, excluded, cfg,
    )
    _tick(timings, "renumber", clock)
    return {
        "labels": labels,
        "n_objects": int(order.size),
        "objects": objects,
        "excluded": excluded,
        "counts": counts,
        "conditions": _conditions(recipe, cfg, scale),
        "timings_s": timings,
    }


# ---------------------------------------------------------------------------
# 공개 함수: 사진 한 장
# ---------------------------------------------------------------------------

def _samples_record(samples):
    """표본색을 분석 조건에 적을 수 있는 꼴({이름: [[R, G, B], ...]})로 바꿉니다."""
    record = {}
    for name, value in samples.items():
        arr = np.asarray(value, dtype=np.float64)
        rows = arr.reshape(1, -1) if arr.ndim == 1 else arr
        record[str(name)] = [[int(v) if float(v).is_integer() else float(v) for v in row] for row in rows]
    return record


def _plain(value):
    """numpy 값과 튜플을 JSON 으로 쓸 수 있는 파이썬 값으로 바꿉니다."""
    if isinstance(value, dict):
        return {str(k): _plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(v) for v in value]
    if isinstance(value, np.ndarray):
        # 배경색처럼 배열로 받은 인자도 분석조건.json 에 쓸 수 있도록 목록으로 바꿉니다.
        return [_plain(v) for v in value.tolist()]
    if isinstance(value, np.generic):
        return value.item()
    return value


def _library_versions():
    import PIL
    import scipy
    import skimage
    return {
        "plantimg": __version__,
        "numpy": np.__version__,
        "opencv": cv2.__version__,
        "scipy": scipy.__version__,
        "scikit-image": skimage.__version__,
        "Pillow": PIL.__version__,
    }


def analyze_image(rgb, samples=None, auto=None, mm_per_px=None, recipe="종자", settings=None,
                  background="배경", with_color=None):
    """사진 한 장을 SPEC 3장의 순서로 끝까지 처리합니다(형태 계측, 색 범주 비율, 평균 색).

    순서: 분류(표본색: classify_by_samples → mask_from_labels, 또는 자동 임계값: segment_auto)
          → separate_objects(잡티·분리·구멍·가장자리·최소 면적·번호) → measure_labels(mm 또는 px)
          → (표본색이 있으면) category_ratios, mean_color.

    매개변수
        rgb        : (H, W, 3) uint8 영상(원본 해상도. 축소본을 넣지 마십시오).
        samples    : 표본색 분류(SPEC 5.1)의 {'범주': (R, G, B) 또는 [(R, G, B), ...]}. 배경 범주를 넣습니다.
        auto       : 자동 임계값(SPEC 5.2) 설정. True(기본: Otsu) 또는 segment_auto 의 인자 dict
                     (예: {'method': 'triangle'}, {'method': 'manual', 'value': 12.0}).
                     samples 와 auto 가운데 하나만 줍니다.
        mm_per_px  : 축척(mm/px). None 이면 결과를 px 단위로 내고 분석 조건에 '축척 없음'을 적습니다(SPEC 10장).
        recipe, settings : separate_objects 와 같습니다.
        background : 표본색 분류에서 배경으로 볼 범주 이름(하나 또는 여럿). 기본 '배경'.
        with_color : 범주 비율·평균 색을 낼지. None 이면 samples 를 줬을 때만 냅니다. 자동 임계값에서
                     True 로 주면 평균 색만 냅니다(범주가 없으므로 비율은 None).

    돌려주는 값: dict
        'labels'     : 최종 물체 라벨 영상(int32, 0 = 배경). separate_objects 와 같습니다.
        'rows'       : measure_labels(labels, mm_per_px) 의 결과(물체 번호 순서. 4장의 키).
        'unit'       : 'mm' 또는 'px'.
        'objects', 'excluded', 'counts' : separate_objects 와 같습니다(주의 표시와 뺀 물체).
        'ratios'     : category_ratios 의 결과({번호: {...}}) 또는 None.
        'colors'     : mean_color 의 결과({번호: {...}}) 또는 None.
        'category_labels', 'category_names' : 표본색 분류 결과(QA 그림의 색 범주용). 자동 임계값이면 None.
        'auto_info'  : segment_auto 의 info(자동 임계값일 때만, 아니면 None).
        'conditions' : 분석 조건 기록용 dict(JSON 으로 쓸 수 있는 값). 'segmentation', 'objects'(separate_objects
                       의 조건), 'scale', 'image', 'versions', 'notes' 를 담습니다. 파일 이름·SHA-256·실행
                       시각은 이 함수가 모르므로 부르는 쪽(Phase 7)이 더합니다.
        'timings_s'  : 단계별 걸린 시간(초). 결과 값이 아니며 실행마다 달라집니다.

    결과 수치는 잰 그대로입니다. 메운 구멍의 픽셀은 색 범주가 '배경'으로 남아 비율의 분모에는 들어가고
    분자에는 들어가지 않습니다(plantimg.ratio.category_ratios).
    """
    if (samples is None) == (auto is None or auto is False):
        raise ValueError("samples(표본색)와 auto(자동 임계값) 가운데 하나만 주십시오.")
    scale = _check_scale(mm_per_px)
    resolve_settings(recipe, settings, scale)              # 영상을 다루기 전에 설정 잘못을 알립니다
    timings = {}
    notes = []
    t0 = time.perf_counter()

    cat = names = auto_info = None
    if samples is not None:
        cat, names = classify_by_samples(rgb, samples)
        timings["classify"] = time.perf_counter() - t0
        t = time.perf_counter()
        mask = mask_from_labels(cat, names, background=background)
        timings["mask"] = time.perf_counter() - t
        bg_names = [background] if isinstance(background, str) else list(background)
        segmentation = {
            "method": "표본색 분류(SPEC 5.1)",
            "color_distance": "CIELAB(D65) 유클리드 거리 CIE76 ΔE*ab, 가장 가까운 표본의 범주",
            "samples": _samples_record(samples),
            "category_names": list(names),
            "background": bg_names,
        }
    else:
        kwargs = {} if auto is True else dict(auto)
        mask, auto_info = segment_auto(rgb, **kwargs)
        timings["segment_auto"] = time.perf_counter() - t0
        bg_names = []
        segmentation = {"method": "자동 임계값(SPEC 5.2)", "arguments": _plain(kwargs), "result": _plain(auto_info)}
        if auto_info.get("note"):
            notes.append(auto_info["note"])

    t = time.perf_counter()
    seg = separate_objects(mask, recipe=recipe, settings=settings, mm_per_px=scale)
    del mask
    timings["separate_objects"] = time.perf_counter() - t
    for name, value in seg["timings_s"].items():
        timings["separate_objects." + name] = value
    labels = seg["labels"]

    t = time.perf_counter()
    rows = measure_labels(labels, mm_per_px=scale)
    timings["measure"] = time.perf_counter() - t

    if with_color is None:
        with_color = samples is not None
    ratios = colors = None
    if with_color:
        t = time.perf_counter()
        if cat is not None:
            ratios = category_ratios(cat, names, labels, exclude=tuple(bg_names))
        timings["category_ratios"] = time.perf_counter() - t
        t = time.perf_counter()
        colors = mean_color(rgb, labels)
        timings["mean_color"] = time.perf_counter() - t
    timings["total"] = time.perf_counter() - t0

    if scale is None:
        notes.append("축척 없음: 결과는 px 단위입니다(길이 px, 면적 px²).")
    conditions = {
        "image": {"height": int(np.shape(rgb)[0]), "width": int(np.shape(rgb)[1])},
        "segmentation": segmentation,
        "objects": seg["conditions"],
        "scale": {
            "mm_per_px": scale,
            "unit": "mm" if scale is not None else "px",
            "status": "축척 있음" if scale is not None else "축척 없음",
        },
        "measure": "ImageJ 1.x Analyze Particles 정의(8-연결, 구멍 제외, docs/SPEC.md 4장)",
        "color": {"ratios": ratios is not None, "mean_color": colors is not None,
                  "ratio_denominator": "물체 면적(메운 구멍 포함)"},
        "versions": _library_versions(),
        "notes": notes,
    }
    return {
        "labels": labels,
        "rows": rows,
        "unit": "mm" if scale is not None else "px",
        "objects": seg["objects"],
        "excluded": seg["excluded"],
        "counts": seg["counts"],
        "ratios": ratios,
        "colors": colors,
        "category_labels": cat,
        "category_names": names,
        "auto_info": auto_info,
        "conditions": conditions,
        "timings_s": timings,
    }
