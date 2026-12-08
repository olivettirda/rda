"""Phase 3 의 3)·4)번: 사진마다 물체 분리 결과를 QA 그림으로 그리고, 물체 수와 걸린 시간을 표로 냅니다.

쓰는 법(프로젝트 루트에서)
    python tools/phase3_qa.py                         # samples/ 가 있으면 그것, 없으면 합성 시범 영상 세 장
    python tools/phase3_qa.py <입력 폴더>              # 그 폴더의 영상 전부(.png .tif .tiff .jpg .jpeg .bmp)
    python tools/phase3_qa.py <입력 폴더> --out results/phase3_QA --recipe 종자 --no-split

하는 일
    1) 입력 폴더를 정합니다. 주지 않았고 samples/ 도 없으면 합성 시범 영상 세 장(검정 배경 현미 스캔 600 dpi,
       흰 배경 잎 300 dpi, 밝은 배경 염색 줄기 단면 1200 dpi)과 그 정답(phase3_demo_truth.json)을
       results/phase3_demo_input/ 에 만들어 씁니다. 실제 사진이 아니라는 것을 표에 '합성'으로 적습니다.
    2) 사진마다 read_image → read_dpi(있으면 mm/px) → plantimg.pipeline.analyze_image(자동 임계값 Otsu.
       사용자 표본색이 없으므로) → plantimg.qa.draw_qa → <out>/<원본 이름>_QA.jpg(write_image).
       이름이 같고 확장자만 다른 사진(낟알.png, 낟알.tif)은 확장자를 넣어 <원본 이름>_<확장자>_QA.jpg 로
       씁니다(덮어쓰지 않게).
       QA 그림의 표시는 docs/DESIGN.md 2.4 를 따릅니다(그리는 것은 plantimg.qa.draw_qa 입니다).
       - 흰 실선(양쪽에 검은 선) = 잰 물체. 번호 알약의 숫자는 결과표의 물체 번호와 같습니다.
       - 흰·검 점선 + 번호 옆 '!' = 주의 물체(붙은 물체를 나눠 생긴 물체, 영상 테두리에 닿은 물체).
       - 흰·검 점선 + 번호 옆 '?' = 분리 의심(사용자 결정 D2).
       - 가는 점선 상자 + '테두리'·'작음' 알약 = 뺀 물체(재지 않은 물체).
       - 왼쪽 위 상자 = 줄마다 '주의' 라벨 + 이유 한 줄(analyze_image 경고의 banner). 범주 지도를 그리면
         그 아래에 표본색과 범주 이름이 붙습니다.
       analyze_image 가 돌려준 경고('warnings')의 banner(이유 한 줄)를 나온 순서대로, 같은 글은 한 번만
       draw_qa(banner=...) 에 넘깁니다. '주의' 라벨은 draw_qa 가 붙이므로 여기서는 붙이지 않습니다.
       경고가 없으면 banner=None 입니다. 'warnings' 키가 없는 예전 결과이면 예전처럼 축척이 없을 때만
       NO_SCALE_BANNER 를 넘깁니다. NO_SCALE_BANNER 는 plantimg.pipeline.NO_SCALE_BANNER 와 같은 객체입니다
       (두 곳에 다른 글이 생기지 않게 그대로 가져다 씁니다).
    3) 표준 출력과 <out>/phase3_summary.csv(utf-8-sig)에 표를 냅니다. 사진마다 주의의 설명(message)과
       권고(advice)를 표준 출력에 적습니다. 주의 이름(축척 없음, 흐린 테두리, 분리 의심. WARNING_NAMES)은
       표준 출력의 표에만 '주의' 칸으로 적고 CSV 에는 쓰지 않습니다(CLAUDE.md, DESIGN 6장 '주의'·11장: 주의는
       화면과 QA 그림에만 보이고 산출 파일에는 쓰지 않습니다).
       표준 출력에는 cp949 로 인코딩되는 글자만 씁니다(한국어 Windows 에서 출력을 파일·파이프로 돌리면 cp949
       입니다). 파일·폴더 이름에 cp949 밖 글자(이모지 등)가 있으면 화면에는 그 글자를 '?'(CONSOLE_REPLACEMENT)로
       적고 끝에 안내 한 줄(CONSOLE_REPLACED_NOTE)을 씁니다. 실제 파일 경로, QA 그림 파일 이름, CSV 의 '파일' 칸은
       원래 이름 그대로입니다(검증 지적 V-03: 예전에는 UnicodeEncodeError 로 멈춰 CSV 가 만들어지지 않았습니다).
    4) '이상해 보이는 점' 칸에는 기계적으로 알 수 있는 것만 적습니다(물체 0개, 한 물체가 영상 넓이의 30 % 초과,
       분리된 물체가 절반 이상, 합성 정답과 개수·넓이가 다름, 자동 임계값의 알림).
       고치지 않습니다(docs/PROMPTS.md Phase 3 의 4: 고치는 방법은 사용자가 그림을 본 뒤에 정합니다).
       이 표는 QA 요약표이며 결과표(개체별 값)가 아닙니다.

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
    CAUTION_MARK, EXCLUDED_TAGS, NOTICE_FOLD, NOTICE_LABEL, SUSPECT_FLAG, SUSPECT_MARK, draw_qa,
)
from plantimg.scale import mm_per_px_from_dpi, read_dpi  # noqa: E402

IMAGE_EXTENSIONS = (".png", ".tif", ".tiff", ".jpg", ".jpeg", ".bmp")
TRUTH_FILE = "phase3_demo_truth.json"
SUMMARY_FILE = "phase3_summary.csv"
DEMO_DIR = os.path.join(ROOT, "results", "phase3_demo_input")
DEFAULT_OUT = os.path.join(ROOT, "results", "phase3_QA")

LARGE_OBJECT_FRACTION = 0.30      # 한 물체가 영상 넓이의 30 % 를 넘으면 이상한 점으로 적습니다.
AREA_MISMATCH_FRACTION = 0.05     # 합성 정답과 물체 넓이 합이 5 % 넘게 다르면 적습니다.

# QA 요약표의 열(phase3_summary.csv 와 표준 출력의 표). '뺀 물체' 의 이유 이름은 QA 그림의 알약 글자
# (plantimg.qa.EXCLUDED_TAGS: '테두리', '작음')와 같게 씁니다.
COLUMNS = [
    "파일", "합성 여부", "레시피", "크기(px)", "dpi", "물체 수", "분리로 생긴 물체 수",
    "뺀 물체 수(테두리·작음)", "걸린 시간(초)", "분석만(초)", "이상해 보이는 점",
]
# 표준 출력(화면)의 표에만 더하는 열. 주의는 화면과 QA 그림에만 보이고 CSV 에는 쓰지 않습니다(DESIGN 6·11장).
NOTICE_COLUMN = "주의"
TABLE_COLUMNS = COLUMNS + [NOTICE_COLUMN]

# analyze_image 경고 code 의 한국어 짧은 이름(화면의 표와 사진별 설명 줄에 씁니다). 순서는
# plantimg.pipeline.WARNING_ORDER 와 같습니다. 여기에 없는 code 는 code 그대로 적습니다.
WARNING_NAMES = {
    "no_scale": "축척 없음",
    "edge_midtone_category": "흐린 테두리",
    "split_suspect": "분리 의심",
}

# 표준 출력(화면)에 쓰는 글의 글자표. 한국어 Windows 에서 출력을 파일·파이프로 돌리면 cp949 이므로, 화면에는
# cp949 로 인코딩되는 글자만 씁니다. 그렇지 않은 글자(사용자가 정한 파일 이름의 이모지 등)는 CONSOLE_REPLACEMENT
# 로 바꿔 적고, 그런 일이 있었으면 끝에 CONSOLE_REPLACED_NOTE 를 한 번 씁니다(검증 지적 V-03).
CONSOLE_ENCODING = "cp949"
CONSOLE_REPLACEMENT = "?"
CONSOLE_REPLACED_NOTE = ("파일·폴더 이름에서 화면에 쓸 수 없는 글자(이모지 등)는 '?'로 적었습니다. "
                         "표 파일(CSV)의 '파일' 칸과 QA 그림 파일 이름은 원래 이름 그대로입니다.")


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
    if dpi is None:
        return "없음(px 단위)"
    x, y = dpi
    if math.isclose(x, y, rel_tol=1e-6):
        return "%g" % round(x, 2)
    return "%g×%g" % (round(x, 2), round(y, 2))


# QA 그림의 '축척 없음' 주의 줄(이유 한 줄)입니다. plantimg.pipeline.NO_SCALE_BANNER 를 그대로 가져다 쓰므로
# (위의 import) 이 도구와 analyze_image 의 글이 언제나 같습니다. 'warnings' 키가 없는 예전 결과에서만 직접 씁니다.
# 예전 값은 영문 'NO SCALE - values in px' 였습니다(그때 draw_qa 는 ASCII 만 받았습니다).


def banner_lines(res):
    """analyze_image 결과에서 QA 그림 왼쪽 위에 쓸 주의 줄(이유) 목록을 만듭니다. 쓸 줄이 없으면 None.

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
    """analyze_image 결과의 주의 이름 목록(한국어 짧은 이름, 나온 순서, 같은 이름은 한 번)."""
    out = []
    for code in warning_codes(res):
        name = warning_name(code)
        if name not in out:
            out.append(name)
    return out


def warning_text_lines(res):
    """표준 출력에 사진마다 적을 주의 설명 줄(들여쓰기 포함). 'warnings' 가 없거나 비었으면 빈 목록.

    꼴: '    주의 - <짧은 이름>: <message>' 와, 권고가 있으면 그 아래 '      권고: <advice>'.
    QA 그림의 주의 줄과 같이 경고의 level('info'·'warning')과 상관없이 '주의' 라벨을 씁니다.
    """
    lines = []
    for w in res.get("warnings") or ():
        if not isinstance(w, dict):
            continue
        lines.append("    %s - %s: %s" % (NOTICE_LABEL, warning_name(w.get("code", "")),
                                         str(w.get("message", "")).strip()))
        advice = str(w.get("advice") or "").strip()
        if advice:
            lines.append("      권고: %s" % advice)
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


def process_one(path, out_dir, recipe, settings, truth=None, qa_name=None):
    """사진 한 장을 처리해 QA 그림을 쓰고 표의 한 줄(dict)을 돌려줍니다.

    qa_name: QA 그림 파일 이름. None 이면 <원본 이름>_QA.jpg 입니다(run 은 qa_file_names 로 정해 넘깁니다).
    """
    t0 = time.perf_counter()
    rgb = read_image(path)
    try:
        dpi = read_dpi(path)
    except Exception:              # 해상도 머리를 못 읽어도 px 단위로 계속합니다
        dpi = None
    scale = None
    scale_note = ""
    if dpi is not None:
        try:
            scale = mm_per_px_from_dpi(dpi)
        except Exception as e:
            scale_note = "축척을 쓰지 않음(%s)" % (e,)
    t1 = time.perf_counter()
    res = analyze_image(rgb, auto=True, mm_per_px=scale, recipe=recipe, settings=settings)
    t_analysis = time.perf_counter() - t1
    banner = banner_lines(res)
    qa = draw_qa(rgb, res["labels"], flags=res["objects"], excluded=res["excluded"], banner=banner)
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
    codes = warning_codes(res)
    names = warning_names(res)
    odd = odd_points(n, n_split, max(areas) if areas else 0, h * w,
                     object_area_sum=int(sum(areas)), truth=truth, notes=notes)
    row = {
        "파일": os.path.basename(path),
        "합성 여부": "합성" if truth is not None else "아니오",
        "레시피": recipe + (" + 분리" if settings.get("split") else ""),
        "크기(px)": "%d×%d" % (w, h),
        "dpi": _dpi_text(dpi),
        "물체 수": n,
        "분리로 생긴 물체 수": n_split,
        "뺀 물체 수(테두리·작음)": "%d(%s %d, %s %d)" % (n_ex_edge + n_ex_small, EXCLUDED_TAGS["edge"], n_ex_edge,
                                                       EXCLUDED_TAGS["small"], n_ex_small),
        "걸린 시간(초)": "%.2f" % elapsed,
        "분석만(초)": "%.2f" % t_analysis,
        "이상해 보이는 점": "; ".join(odd) if odd else "",
        NOTICE_COLUMN: ", ".join(names),        # 화면의 표에만 씁니다(CSV 에는 쓰지 않음)
    }
    extra = {
        "qa_path": qa_path,
        "edge_flagged": n_edge_flag,
        "threshold": res["auto_info"].get("threshold") if res["auto_info"] else None,
        "object_area_sum": int(sum(areas)),
        "unit": res["unit"],
        "banner": banner,
        "warning_codes": codes,
        "warning_names": names,
        "warning_lines": warning_text_lines(res),
        "split_suspect": sum(1 for o in objects if SUSPECT_FLAG in o.get("flags", ())),
    }
    return row, extra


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


def legend_lines():
    """표준 출력에 낼 'QA 그림 읽는 법' 줄 목록. 그림 규칙(docs/DESIGN.md 2.4, plantimg.qa)과 같은 말을 씁니다."""
    fold = NOTICE_FOLD.replace("%d", "N")
    return [
        "QA 그림 읽는 법",
        "  - 흰 실선(양쪽에 검은 선): 잰 물체입니다. 알약 안 숫자는 물체 번호이고 결과표의 번호와 같습니다.",
        "  - 흰·검 점선 + 번호 옆 '%s': 주의 물체입니다. 붙은 물체를 나눠 생긴 물체이거나 영상 테두리에 닿은 "
        "물체입니다." % CAUTION_MARK,
        "  - 흰·검 점선 + 번호 옆 '%s': 분리 의심입니다. 덩어리 가운데에 생긴 낟알 아닌 조각일 수도, 사방이 다른 "
        "낟알에 둘러싸인 낟알일 수도 있습니다. 그림을 보고 판단해 주십시오." % SUSPECT_MARK,
        "  - 가는 점선 상자 + '%s'·'%s': 뺀 물체입니다(재지 않음). '%s'는 영상 테두리에 닿아서, '%s'은 최소 "
        "면적보다 작아서 뺐습니다." % (EXCLUDED_TAGS["edge"], EXCLUDED_TAGS["small"], EXCLUDED_TAGS["edge"],
                                     EXCLUDED_TAGS["small"]),
        "  - 왼쪽 위 상자: 줄마다 '%s' 라벨과 이유 한 줄입니다. 범주 지도를 그리면 그 아래에 표본색과 범주 이름이 "
        "붙습니다." % NOTICE_LABEL,
        "  - 주의 줄이 많으면 마지막 줄 '%s'에 그림에 쓰지 못한 주의 수를 적습니다. 내용은 위의 사진별 주의 "
        "설명에 있습니다." % fold,
        "  - 값은 그림과 상관없이 잰 그대로입니다. 주의 표시는 값을 바꾸지 않습니다.",
    ]


def run(input_dir=None, out_dir=DEFAULT_OUT, recipe="종자", split=True, stream=None):
    """표를 만들고 (rows, failures) 를 돌려줍니다. stream 이 있으면 진행 상황과 표를 씁니다.

    stream 에 쓰는 글은 모두 console_text 를 거칩니다(cp949 로 인코딩되지 않는 글자는 '?'). 그래서 파일 이름에
    이모지가 있어도 cp949 표준 출력에서 멈추지 않습니다(검증 지적 V-03). rows 와 CSV 는 원래 이름 그대로입니다.
    """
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

    rows, failures = [], []
    paths = list_images(input_dir)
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
            row, extra = process_one(path, out_dir, r_name, settings, truth, qa_name=qa_name)
        except Exception as e:  # 한 장이 실패해도 나머지를 계속합니다
            failures.append((name, "%s: %s" % (type(e).__name__, e)))
            traceback.print_exc(file=sys.stderr)
            continue
        rows.append(row)
        say("  %s → %s (물체 %s개, %s초)" % (name, os.path.basename(extra["qa_path"]), row["물체 수"],
                                          row["걸린 시간(초)"]))
        for line in extra["warning_lines"]:
            say(line)

    csv_path = os.path.join(out_dir, SUMMARY_FILE)
    write_summary_csv(csv_path, rows)
    say()
    if any(r["합성 여부"] == "합성" for r in rows):
        say("※ '합성' 표시 줄은 프로그램이 만든 합성 영상입니다. 실제 사진의 결과가 아닙니다.")
    say(format_table(rows))
    say()
    for line in legend_lines():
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
    args = parser.parse_args(argv)
    _, failures = run(args.input, args.out, args.recipe, not args.no_split)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
