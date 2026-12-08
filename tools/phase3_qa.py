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
       씁니다(덮어쓰지 않게). analyze_image 가 돌려준 경고('warnings')의 banner 줄을 같은 글자는 한 번만
       QA 그림 왼쪽 위에 씁니다(예: 축척이 없으면 'NO SCALE - values in px'. SPEC 11장 주의 표시. 한글 글꼴
       파일이 아직 없어 영문으로 씁니다). 'warnings' 가 없는 예전 결과이면 예전처럼 축척이 없을 때만
       NO_SCALE_BANNER 를 씁니다. 분리 의심 물체는 QA 그림에서 번호 뒤 노란 '?' 로 보입니다.
    3) 표준 출력과 <out>/phase3_summary.csv(utf-8-sig)에 표를 냅니다. 사진마다 경고의 설명(message)과
       권고(advice)를 표준 출력에 적습니다.
    4) '이상해 보이는 점' 칸에는 기계적으로 알 수 있는 것만 적습니다(물체 0개, 한 물체가 영상 넓이의 30 % 초과,
       분리된 물체가 절반 이상, 합성 정답과 개수·넓이가 다름, 자동 임계값의 알림, analyze_image 경고의 code).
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
import csv
import json
import math
import os
import struct
import sys
import time
import traceback
import zlib

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from plantimg.api import read_image, write_image  # noqa: E402
from plantimg.pipeline import analyze_image  # noqa: E402
from plantimg.qa import EXCLUDED_TAGS, OUTLINE_COLORS, SUSPECT_COLOR, SUSPECT_FLAG, SUSPECT_MARK, draw_qa  # noqa: E402
from plantimg.scale import mm_per_px_from_dpi, read_dpi  # noqa: E402

IMAGE_EXTENSIONS = (".png", ".tif", ".tiff", ".jpg", ".jpeg", ".bmp")
TRUTH_FILE = "phase3_demo_truth.json"
SUMMARY_FILE = "phase3_summary.csv"
DEMO_DIR = os.path.join(ROOT, "results", "phase3_demo_input")
DEFAULT_OUT = os.path.join(ROOT, "results", "phase3_QA")

LARGE_OBJECT_FRACTION = 0.30      # 한 물체가 영상 넓이의 30 % 를 넘으면 이상한 점으로 적습니다.
AREA_MISMATCH_FRACTION = 0.05     # 합성 정답과 물체 넓이 합이 5 % 넘게 다르면 적습니다.

COLUMNS = [
    "파일", "합성 여부", "레시피", "크기(px)", "dpi", "물체 수", "분리로 생긴 물체 수",
    "뺀 물체 수(가장자리·작은 것)", "걸린 시간(초)", "분석만(초)", "이상해 보이는 점",
]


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
    # 잡티: 빈 칸에 최소 면적(50 px)보다 작은 먼지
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
    # 부스러기 잡티 두 개(최소 면적 50 px 보다 작음)
    _paint(img, _disc(shape, 600.0, 820.0, 3.0), (90, 120, 70))
    _paint(img, _disc(shape, 1000.0, 120.0, 2.5), (90, 120, 70))
    union = np.logical_or.reduce(masks)
    if _components(union) != 4:
        raise RuntimeError("합성 잎 영상의 잎 수가 설계와 다릅니다(생성기 오류).")
    truth = {
        "description": "합성: 흰 배경의 잎 300 dpi(잎 4장, 그중 1장은 오른쪽 변에 닿음, 병반·잎맥, 잡티 2)",
        "recipe": "잎",
        "settings": {},
        "dpi": 300,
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


NO_SCALE_BANNER = "NO SCALE - values in px"   # QA 그림의 '축척 없음' 표시(ASCII 만 쓸 수 있음)


def banner_lines(res):
    """analyze_image 결과에서 QA 그림 왼쪽 위에 쓸 주의 줄 목록을 만듭니다. 쓸 줄이 없으면 None.

    - res 에 'warnings' 가 있으면: 경고마다의 'banner' 를 나온 순서대로, 같은 글자는 한 번만 씁니다.
      banner 가 비었거나 없는 경고는 건너뜁니다. 경고가 없으면(빈 목록) None 입니다.
    - 'warnings' 가 없는 예전 결과이면: 예전처럼 단위가 'px'(축척 없음)일 때만 [NO_SCALE_BANNER] 입니다.
    """
    warnings = res.get("warnings")
    if warnings is None:
        return [NO_SCALE_BANNER] if res.get("unit") == "px" else None
    out = []
    for w in warnings:
        text = w.get("banner") if isinstance(w, dict) else None
        if isinstance(text, str) and text.strip() and text not in out:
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


def warning_text_lines(res):
    """표준 출력에 사진마다 적을 경고 설명 줄(들여쓰기 포함). 'warnings' 가 없거나 비었으면 빈 목록."""
    lines = []
    for w in res.get("warnings") or ():
        if not isinstance(w, dict):
            continue
        kind = "알림" if w.get("level") == "info" else "경고"
        lines.append("    [%s %s] %s" % (kind, w.get("code", ""), str(w.get("message", "")).strip()))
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
        notes.append("가장자리로 뺀 물체가 합성 정답 %d개와 다름(%+d)"
                     % (truth["n_excluded_edge"], n_ex_edge - truth["n_excluded_edge"]))
    codes = warning_codes(res)
    if codes:
        notes.append("경고: %s" % ", ".join(codes))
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
        "뺀 물체 수(가장자리·작은 것)": "%d(가장자리 %d, 작음 %d)" % (n_ex_edge + n_ex_small, n_ex_edge, n_ex_small),
        "걸린 시간(초)": "%.2f" % elapsed,
        "분석만(초)": "%.2f" % t_analysis,
        "이상해 보이는 점": "; ".join(odd) if odd else "",
    }
    extra = {
        "qa_path": qa_path,
        "edge_flagged": n_edge_flag,
        "threshold": res["auto_info"].get("threshold") if res["auto_info"] else None,
        "object_area_sum": int(sum(areas)),
        "unit": res["unit"],
        "banner": banner,
        "warning_codes": codes,
        "warning_lines": warning_text_lines(res),
        "split_suspect": sum(1 for o in objects if SUSPECT_FLAG in o.get("flags", ())),
    }
    return row, extra


def format_table(rows):
    """마크다운 표 문자열."""
    lines = ["| " + " | ".join(COLUMNS) + " |", "|" + "---|" * len(COLUMNS)]
    for r in rows:
        lines.append("| " + " | ".join(str(r[c]) for c in COLUMNS) + " |")
    return "\n".join(lines)


def write_summary_csv(path, rows):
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


def run(input_dir=None, out_dir=DEFAULT_OUT, recipe="종자", split=True, stream=None):
    """표를 만들고 (rows, failures) 를 돌려줍니다. stream 이 있으면 진행 상황과 표를 씁니다."""
    stream = stream if stream is not None else sys.stdout
    made_demo = False
    if input_dir is None:
        samples = os.path.join(ROOT, "samples")
        if os.path.isdir(samples):
            input_dir = samples
        else:
            input_dir = make_demo_inputs(DEMO_DIR)
            made_demo = True
    if not os.path.isdir(input_dir):
        raise SystemExit("입력 폴더가 없습니다: %s" % input_dir)
    if _is_inside(out_dir, input_dir):
        raise SystemExit("결과 폴더(%s)가 입력 폴더 안에 있습니다. 입력 폴더에는 아무것도 쓰지 않으므로 다른 곳을 "
                         "주십시오." % out_dir)
    truth_all = {}
    truth_path = os.path.join(input_dir, TRUTH_FILE)
    if os.path.isfile(truth_path):
        with open(truth_path, encoding="utf-8") as f:
            truth_all = json.load(f).get("images", {})

    os.makedirs(out_dir, exist_ok=True)
    if made_demo:
        print("samples/ 가 없어 합성 시범 영상 세 장을 만들었습니다(실제 사진이 아닙니다): %s" % input_dir, file=stream)
    print("입력: %s" % input_dir, file=stream)
    print("결과: %s" % out_dir, file=stream)
    print("분리 방식: 자동 임계값(Otsu, 배경색은 영상 가장자리에서 추정). 사용자 표본색이 없어서입니다.", file=stream)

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
        print("  %s → %s (물체 %s개, %s초)" % (name, os.path.basename(extra["qa_path"]), row["물체 수"],
                                            row["걸린 시간(초)"]), file=stream)
        for line in extra["warning_lines"]:
            print(line, file=stream)

    csv_path = os.path.join(out_dir, SUMMARY_FILE)
    write_summary_csv(csv_path, rows)
    print("", file=stream)
    if any(r["합성 여부"] == "합성" for r in rows):
        print("※ '합성' 표시 줄은 프로그램이 만든 합성 영상입니다. 실제 사진의 결과가 아닙니다.", file=stream)
    print(format_table(rows), file=stream)
    print("", file=stream)
    print("QA 그림의 표시: 윤곽 하늘색 %s = 보통, 자홍 %s = 분리로 생긴 물체, 주황 %s = 테두리에 닿음, 빨강 %s = 둘 다;"
          " 회색 점선 상자 = 뺀 물체(%s). 숫자 = 물체 번호(결과표의 번호와 같음)."
          % (OUTLINE_COLORS["normal"], OUTLINE_COLORS["split"], OUTLINE_COLORS["edge"], OUTLINE_COLORS["split+edge"],
             ", ".join("%s = %s" % (v, {"edge": "가장자리", "small": "최소 면적 미만"}[k])
                       for k, v in EXCLUDED_TAGS.items())), file=stream)
    print("번호 뒤 노란 '%s'(노랑 %s 번호) = 분리 의심: 붙은 덩어리를 나눈 뒤 따로 남은 조각일 수 있습니다(예: 세 알·네 알 "
          "덩어리 가운데의 쐐기 조각). 값은 ImageJ 와 같이 한 물체로 둔 그대로이며, 그림을 보고 판단해 주십시오."
          % (SUSPECT_MARK, SUSPECT_COLOR), file=stream)
    print("왼쪽 위 노란 글자 = 그림 전체에 걸린 주의(분석에서 나온 경고). '%s' = 축척 없음(값이 px 단위). "
          "줄이 많으면 마지막 줄 '...(+N)' 은 그림에 다 쓰지 못한 주의 N 줄이며, 내용은 위의 사진별 경고 설명에 "
          "있습니다." % NO_SCALE_BANNER, file=stream)
    print("걸린 시간(초) = 읽기부터 QA 그림 저장까지, 분석만(초) = analyze_image(분류·분리·계측).", file=stream)
    print("표: %s" % csv_path, file=stream)
    if failures:
        print("", file=stream)
        print("실패한 사진 %d장:" % len(failures), file=stream)
        for name, msg in failures:
            print("  - %s: %s" % (name, msg), file=stream)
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
