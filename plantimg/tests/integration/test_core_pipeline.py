"""코어 엔진 통합 시험: 합성 '스캔' 한 장을 처음부터 끝까지 흘려 보냅니다.

흐름(docs/SPEC.md 3장)
    한글·공백·괄호 경로의 600 dpi PNG → read_image → read_dpi → mm/px
    → sample_color(스포이트) → classify_by_samples → mask_from_labels
    → postprocess(종자 기본값) → split_touching → measure_objects(mm)
    → category_ratios, mean_color
    그리고 같은 사진을 한 함수로 묶은 흐름 plantimg.pipeline.analyze_image(분리 → 라벨별 구멍 처리 →
    가장자리 제외 → 최소 면적, 10절)에도 넣어, 이 장면에서 두 흐름의 결과가 한 비트까지 같은지 봅니다.
    두 흐름이 달라지는 장면(검증 보고 I-01, G-01)은 11절에 따로 둡니다.

기대값의 출처는 둘뿐입니다. 구현의 출력에서 베낀 값은 없습니다.
    (가) 합성 영상을 만들 때 아는 정답(낟알 수, 픽셀 수, 색)
    (나) 단계 사이의 약속(같은 순서·같은 픽셀·같은 비트)

단위 시험이 함수 하나씩을 본다면, 여기서는 '앞 단계의 출력을 뒤 단계가 그대로 받아도
값이 어긋나지 않는가'를 봅니다. 장면은 이 파일 안에서 만들고 plantimg 를 쓰지 않습니다.
"""

import math
import os
import struct
import zlib

import cv2
import numpy as np
import pytest

from plantimg.api import (
    classify_by_samples,
    measure_objects,
    read_image,
    split_touching,
    write_image,
)
from plantimg.measure import label_objects, measure_labels
from plantimg.pipeline import EDGE_EVIDENCE_KEY, analyze_image, separate_objects
from plantimg.ratio import category_ratios, mean_color
from plantimg.scale import mm_per_px_from_dpi, read_dpi, read_resolution
from plantimg.segment import (
    POSTPROCESS_DEFAULTS,
    fill_holes,
    mask_from_labels,
    postprocess,
    sample_color,
)
from plantimg.split import split_touching_info

# ---------------------------------------------------------------------------
# 합성 '스캔' 장면(검정 배경 평판 스캐너, 600 dpi 현미를 흉내 냅니다)
# ---------------------------------------------------------------------------

HEIGHT, WIDTH = 900, 1300
SEED = 20261207

BG = (10, 10, 12)            # 검정 무광 배경
GRAIN = (196, 160, 104)      # 현미(투명부)
CHALK = (236, 232, 214)      # 백색부(심복백)
NOISE = 3                    # 채널마다 ±3 단계의 고른 잡음

A, B = 60, 30                # 낟알 타원의 반지름(px). 600 dpi 에서 약 5.1 × 2.5 mm

# 혼자 떨어진 낟알 6개: (이름, 중심 x, 중심 y, 긴 반지름, 짧은 반지름, 기울기°)
ISOLATED = [
    ("g0", 150.0, 130.0, A, B, 0.0),
    ("g30", 400.0, 130.0, A, B, 30.0),
    ("g60", 650.0, 130.0, A + 6, B - 3, 60.0),
    ("g90", 900.0, 130.0, A, B, 90.0),
    ("g120", 1140.0, 130.0, A - 8, B + 2, 120.0),
    ("g150", 150.0, 400.0, A, B, 150.0),
]
# 맞닿은 쌍 2개. 세로로 선 두 알이 옆구리로 3 px 겹치고, 가로로 누운 두 알이 끝으로 4 px 겹칩니다.
PAIR_SIDE = [("ps_l", 420.0, 400.0, A, B, 90.0), ("ps_r", 420.0 + 2 * B - 3, 400.0, A, B, 90.0)]
PAIR_END = [("pe_l", 720.0, 400.0, A, B, 0.0), ("pe_r", 720.0 + 2 * A - 4, 400.0, A, B, 0.0)]
# 영상 테두리에 닿은 낟알 2개(왼쪽 변, 아래 변). '가장자리 물체 제외'로 빠져야 합니다.
EDGE = [("e_left", 25.0, 680.0, A, B, 0.0), ("e_bottom", 500.0, HEIGHT - 20.0, A, B, 90.0)]
# 반사광(어두운) 구멍: g30 안의 반지름 5 px 원을 배경색으로 칠합니다. '구멍 메우기'로 채워져야 합니다.
HOLE = ("g30", 412.0, 136.0, 5.0)
# 백색부: g150 안의 작은 타원을 CHALK 색으로 칠합니다(범주 비율의 정답).
CHALK_SPOT = ("g150", 150.0, 400.0, 22.0, 11.0, 150.0)
# 잡티: 낟알 색 조각들. 모두 최소 면적(50 px)보다 작습니다. (x0, y0, 너비, 높이)
SPECKS = [(1000, 600, 3, 3), (1100, 650, 7, 7), (1050, 760, 2, 12), (880, 700, 1, 1)]

N_GRAINS_EXPECTED = len(ISOLATED) + len(PAIR_SIDE) + len(PAIR_END)   # 10


def _ellipse(cx, cy, a, b, deg, shape=(HEIGHT, WIDTH)):
    """픽셀 중심이 타원 안(경계 포함)이면 True 인 bool 배열(기본 크기는 HEIGHT × WIDTH)."""
    yy, xx = np.mgrid[0:shape[0], 0:shape[1]]
    x = xx + 0.5 - cx
    y = yy + 0.5 - cy
    t = math.radians(deg)
    u = x * math.cos(t) + y * math.sin(t)
    v = -x * math.sin(t) + y * math.cos(t)
    return (u / a) ** 2 + (v / b) ** 2 <= 1.0


def build_scene():
    """합성 스캔과 정답을 만듭니다. 고정 시드라서 언제 만들어도 같은 영상입니다."""
    grains = {}
    for name, cx, cy, a, b, deg in ISOLATED + PAIR_SIDE + PAIR_END + EDGE:
        grains[name] = _ellipse(cx, cy, a, b, deg)
    hole = _ellipse(HOLE[1], HOLE[2], HOLE[3], HOLE[3], 0.0)
    chalk = _ellipse(*CHALK_SPOT[1:])
    assert not (hole & ~grains[HOLE[0]]).any(), "구멍이 낟알 밖으로 나갔습니다"
    assert not (chalk & ~grains[CHALK_SPOT[0]]).any(), "백색부가 낟알 밖으로 나갔습니다"
    specks = np.zeros((HEIGHT, WIDTH), dtype=bool)
    for x0, y0, w, h in SPECKS:
        specks[y0:y0 + h, x0:x0 + w] = True

    any_grain = np.zeros((HEIGHT, WIDTH), dtype=bool)
    for m in grains.values():
        any_grain |= m
    assert not (specks & any_grain).any()

    base = np.empty((HEIGHT, WIDTH, 3), dtype=np.int16)
    base[...] = BG
    base[any_grain | specks] = GRAIN
    base[chalk] = CHALK
    base[hole] = BG
    rng = np.random.default_rng(SEED)
    noise = rng.integers(-NOISE, NOISE + 1, size=base.shape, dtype=np.int16)
    rgb = np.clip(base + noise, 0, 255).astype(np.uint8)

    interior = [n for n, *_ in ISOLATED + PAIR_SIDE + PAIR_END]
    kept = np.zeros((HEIGHT, WIDTH), dtype=bool)        # 후처리(종자 기본값) 뒤에 남아야 하는 마스크
    for n in interior:
        kept |= grains[n]
    return {
        "rgb": rgb,
        "grains": grains,
        "hole": hole,
        "chalk": chalk,
        "specks": specks,
        "raw_object": (any_grain | specks) & ~hole,     # 분류 직후(후처리 전)의 물체 마스크
        "kept": kept,
    }


def _png_chunk(kind, data):
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))


def add_png_dpi(path, dpi):
    """PNG 파일에 해상도(pHYs) 청크를 끼워 넣습니다. 스캐너가 저장한 파일처럼 만들려는 것입니다.

    write_image 는 해상도를 적지 않습니다. PNG 는 미터당 픽셀 수를 정수로 적으므로
    600 dpi 는 round(600 / 0.0254) = 23622 px/m 가 됩니다.
    """
    with open(path, "rb") as f:
        data = f.read()
    assert data[:8] == b"\x89PNG\r\n\x1a\n" and data[12:16] == b"IHDR"
    end_of_ihdr = 8 + 8 + 13 + 4
    ppm = int(round(dpi / 0.0254))
    phys = _png_chunk(b"pHYs", struct.pack(">IIB", ppm, ppm, 1))
    with open(path, "wb") as f:
        f.write(data[:end_of_ihdr] + phys + data[end_of_ihdr:])
    return ppm


# 스포이트로 찍는 자리(x, y). 배경은 빈 곳, 투명부는 낟알 한가운데, 백색부는 백색부 한가운데입니다.
PICKS = {
    "배경": [(1200.0, 820.0)],
    "투명부": [(150.0, 130.0), (900.0, 130.0)],      # 한 범주에 표본 둘(SPEC 5.1)
    "백색부": [(150.0, 400.0)],
}


def run_pipeline(path, workers=None, chunk_rows=None):
    """SPEC 3장의 흐름을 그대로 돌리고 단계별 결과를 dict 로 돌려줍니다."""
    out = {}
    rgb = read_image(path)
    out["rgb"] = rgb
    out["dpi"] = read_dpi(path)
    mm = mm_per_px_from_dpi(out["dpi"])
    out["mm_per_px"] = mm
    samples = {name: [sample_color(rgb, x, y) for x, y in pts] for name, pts in PICKS.items()}
    out["samples"] = samples
    cat, names = classify_by_samples(rgb, samples, chunk_rows=chunk_rows, workers=workers)
    out["cat"], out["names"] = cat, names
    raw_mask = mask_from_labels(cat, names, background="배경")
    out["raw_mask"] = raw_mask
    mask = postprocess(raw_mask, **POSTPROCESS_DEFAULTS["종자"])
    out["mask"] = mask
    labels, info = split_touching_info(mask)
    out["labels"], out["split_info"] = labels, info
    out["rows_px"] = measure_objects(labels > 0)
    out["rows_mm"] = measure_objects(labels > 0, mm_per_px=mm)
    out["ratios"] = category_ratios(cat, names, labels)
    out["colors"] = mean_color(rgb, labels)
    return out


@pytest.fixture(scope="module")
def scene():
    return build_scene()


@pytest.fixture(scope="module")
def scan_path(scene, tmp_path_factory):
    """한글·공백·괄호가 든 폴더와 파일 이름으로 600 dpi PNG 를 저장합니다."""
    folder = tmp_path_factory.mktemp("스캔 원본 (600dpi) 가나다")
    path = os.path.join(str(folder), "현미 시료 (1)번 #2.png")
    write_image(path, scene["rgb"])
    add_png_dpi(path, 600)
    return path


@pytest.fixture(scope="module")
def result(scan_path):
    return run_pipeline(scan_path)


def _label_of(labels, grain_mask):
    """정답 낟알 마스크와 가장 많이 겹치는 라벨 번호."""
    values = labels[grain_mask]
    values = values[values > 0]
    assert values.size, "이 낟알 자리에 라벨이 하나도 없습니다"
    return int(np.bincount(values).argmax())


# ---------------------------------------------------------------------------
# 1. 읽기와 축척
# ---------------------------------------------------------------------------

def test_한글_경로의_PNG_를_읽으면_만든_영상과_완전히_같다(scene, scan_path, result):
    assert result["rgb"].dtype == np.uint8 and result["rgb"].shape == (HEIGHT, WIDTH, 3)
    assert np.array_equal(result["rgb"], scene["rgb"])


def test_원본_폴더에는_원본_파일_하나만_있다(scan_path, result):
    # 읽기·분석은 원본 폴더에 아무것도 쓰지 않아야 합니다(CLAUDE.md 함정, SPEC 11장).
    assert os.listdir(os.path.dirname(scan_path)) == [os.path.basename(scan_path)]


def test_600dpi_PNG_는_599_9988_로_읽히고_mm_per_px_차이는_백만분의_2(scan_path, result):
    # (가) PNG 는 미터당 픽셀 수를 정수로 적습니다: round(600 / 0.0254) = 23622.
    info = read_resolution(scan_path)
    assert info["raw"] == (23622, 23622) and info["raw_unit"] == "px/m"
    dpi_x, dpi_y = result["dpi"]
    assert dpi_x == dpi_y == 23622 * 0.0254
    assert dpi_x == pytest.approx(599.9988, abs=5e-5)
    mm = result["mm_per_px"]
    assert mm == 25.4 / (23622 * 0.0254)
    nominal = 25.4 / 600.0
    # 파일 값으로 낸 축척은 공칭 600 dpi 보다 길이 2.0e-6, 면적 4.0e-6 만큼 큽니다(상대값).
    assert mm / nominal - 1.0 == pytest.approx(2.0e-6, rel=0.02)
    assert (mm / nominal) ** 2 - 1.0 == pytest.approx(4.0e-6, rel=0.02)
    assert nominal == pytest.approx(0.04233, abs=5e-6)      # SPEC 10장의 값


# ---------------------------------------------------------------------------
# 2. 스포이트 → 분류 → 마스크
# ---------------------------------------------------------------------------

def test_스포이트_표본은_칠한_색에서_잡음_폭_안이다(result):
    truth = {"배경": BG, "투명부": GRAIN, "백색부": CHALK}
    for name, colors in result["samples"].items():
        for color in colors:
            assert all(isinstance(v, int) for v in color)
            assert max(abs(c - t) for c, t in zip(color, truth[name])) <= 1, (name, color)


def test_분류_결과는_uint8_이고_names_는_넣은_순서다(result):
    assert result["names"] == ["배경", "투명부", "백색부"]
    assert result["cat"].dtype == np.uint8 and result["cat"].shape == (HEIGHT, WIDTH)


def test_분류_직후의_범주별_픽셀이_정답과_완전히_같다(scene, result):
    cat, names = result["cat"], result["names"]
    chalk = cat == names.index("백색부")
    grain = cat == names.index("투명부")
    assert np.array_equal(chalk, scene["chalk"])
    assert np.array_equal(grain, scene["raw_object"] & ~scene["chalk"])
    assert np.array_equal(result["raw_mask"], scene["raw_object"])


def test_uint8_범주_라벨을_뒤_단계에_그대로_넘겨도_int32_로_넘긴_것과_같다(result):
    # classify_by_samples 의 labels 는 uint8 입니다. 뒤 단계가 이것으로 산술을 해서 값이
    # 돌아가는(wrap) 곳이 없는지, 넉넉한 정수형으로 바꿔 넘긴 결과와 견줍니다.
    cat8, names, labels = result["cat"], result["names"], result["labels"]
    cat32 = cat8.astype(np.int32)
    assert np.array_equal(mask_from_labels(cat8, names), mask_from_labels(cat32, names))
    assert np.array_equal(mask_from_labels(cat8, names), cat8 != names.index("배경"))
    assert category_ratios(cat8, names, labels) == category_ratios(cat32, names, labels)
    # 물체 라벨이 uint8 이어도(물체가 255개 이하일 때) 같아야 합니다.
    labels8 = labels.astype(np.uint8)
    assert int(labels.max()) < 256
    assert category_ratios(cat8, names, labels8) == result["ratios"]
    assert mean_color(result["rgb"], labels8) == result["colors"]
    assert measure_labels(labels8) == measure_labels(labels)
    # 범주 라벨(uint8)을 마스크 자리에 그대로 넣으면 '0 이 아닌 곳'이 물체입니다.
    assert np.array_equal(postprocess(cat8), cat8 != 0)
    assert np.array_equal(split_touching(cat8), split_touching(cat8 != 0))
    assert measure_objects(cat8) == measure_objects(cat8 != 0)


# ---------------------------------------------------------------------------
# 3. 후처리(종자 기본값): 잡티 제거, 구멍 메우기, 가장자리 물체 제외
# ---------------------------------------------------------------------------

def test_종자_기본값은_SPEC_5_3_표와_같다():
    seed = POSTPROCESS_DEFAULTS["종자"]
    assert seed["fill"] is True and seed["exclude_edges"] is True and seed["min_area"] > 0


def test_후처리_뒤의_마스크가_정답과_완전히_같다(scene, result):
    # 구멍은 메워지고, 잡티 4개와 테두리에 닿은 2알은 빠지고, 나머지 10알은 픽셀 그대로입니다.
    mask = result["mask"]
    assert mask.dtype == np.bool_
    assert not (mask & scene["specks"]).any(), "잡티가 남았습니다"
    for name, *_ in EDGE:
        assert not (mask & scene["grains"][name]).any(), "테두리에 닿은 낟알이 남았습니다: " + name
    assert mask[scene["hole"]].all(), "구멍이 메워지지 않았습니다"
    assert np.array_equal(mask, scene["kept"])


# ---------------------------------------------------------------------------
# 4. 붙은 물체 분리와 계측의 연결
# ---------------------------------------------------------------------------

def test_낟알_수는_10(result):
    info = result["split_info"]
    assert info["n_parents"] == len(ISOLATED) + 2          # 맞닿은 쌍은 덩어리 하나씩
    assert info["n_labels"] == N_GRAINS_EXPECTED
    assert int(result["labels"].max()) == N_GRAINS_EXPECTED
    assert len(result["rows_px"]) == N_GRAINS_EXPECTED
    assert len(info["split_labels"]) == 4                  # 화면에서 표시를 달 대상(SPEC 5.4)


def test_split_touching_의_라벨은_다시_번호를_붙인_것과_같은_순서_같은_픽셀이다(result):
    labels = result["labels"]
    assert labels.dtype == np.int32
    assert np.array_equal(split_touching(result["mask"]), labels)
    # measure_objects(labels > 0) 이 내부에서 붙이는 번호(label_objects)와 완전히 같아야 합니다.
    assert np.array_equal(label_objects(labels > 0), labels)
    # 그러므로 두 길로 잰 결과도 한 비트까지 같습니다.
    assert measure_labels(labels) == result["rows_px"]
    for i, row in enumerate(result["rows_px"], start=1):
        assert row["Label"] == i
        ys, xs = np.nonzero(labels == i)
        assert row["Area"] == ys.size
        assert (row["BX"], row["BY"]) == (xs.min(), ys.min())
        assert (row["Width"], row["Height"]) == (xs.max() - xs.min() + 1, ys.max() - ys.min() + 1)
        assert row["X"] == pytest.approx(xs.mean() + 0.5, abs=1e-9)
        assert row["Y"] == pytest.approx(ys.mean() + 0.5, abs=1e-9)


def test_혼자_있는_낟알의_넓이와_위치는_만들_때의_정답과_같다(scene, result):
    labels, rows = result["labels"], result["rows_px"]
    seen = set()
    for name, cx, cy, a, b, deg in ISOLATED:
        truth = scene["grains"][name]
        k = _label_of(labels, truth)
        seen.add(k)
        assert np.array_equal(labels == k, truth), name     # 구멍이 있던 g30 도 메워져 온전합니다
        row = rows[k - 1]
        assert row["Area"] == int(truth.sum())
        assert row["Area"] == pytest.approx(math.pi * a * b, rel=0.005)
        assert row["X"] == pytest.approx(cx, abs=0.05) and row["Y"] == pytest.approx(cy, abs=0.05)
        # 타원이므로 세 정의의 길이·폭이 모두 2a, 2b 근처입니다(픽셀 계단만큼의 차이).
        assert row["Major"] == pytest.approx(2 * a, rel=0.01)
        assert row["Minor"] == pytest.approx(2 * b, rel=0.01)
        assert row["Feret"] == pytest.approx(2 * a, abs=2.0)
        assert row["MinFeret"] == pytest.approx(2 * b, abs=2.0)
        assert row["RectL"] == pytest.approx(2 * a, abs=2.0)
        assert row["RectW"] == pytest.approx(2 * b, abs=2.0)
        assert not result["split_info"]["is_split"][k]
    assert len(seen) == len(ISOLATED)


@pytest.mark.parametrize("pair", [PAIR_SIDE, PAIR_END], ids=["옆구리로_맞닿음", "끝으로_맞닿음"])
def test_맞닿은_쌍은_둘로_나뉘고_넓이가_정답에서_2퍼센트_안이다(scene, result, pair):
    labels, rows, info = result["labels"], result["rows_px"], result["split_info"]
    (name_l, cx_l, *_), (name_r, cx_r, *_) = pair
    left, right = scene["grains"][name_l], scene["grains"][name_r]
    union = left | right
    k_l, k_r = _label_of(labels, left & ~right), _label_of(labels, right & ~left)
    assert k_l != k_r
    assert info["is_split"][k_l] and info["is_split"][k_r]
    assert info["parent"][k_l] == info["parent"][k_r]
    # 덩어리 밖으로 새지 않고, 잃은 것은 1픽셀 폭의 경계선뿐입니다.
    pieces = (labels == k_l) | (labels == k_r)
    assert not (pieces & ~union).any()
    line = union & ~pieces
    assert 0 < int(line.sum()) <= 2 * max(A, B)
    assert int((labels[union] == 0).sum()) == int(line.sum())
    # 정답: 두 타원은 크기가 같고 좌우 대칭으로 놓였으므로 대칭축(x = 두 중심의 가운데)으로 가른 반쪽.
    axis = (cx_l + cx_r) / 2.0
    xx = np.arange(WIDTH)[None, :] + 0.5
    half_l = int((union & (xx < axis)).sum())
    half_r = int((union & (xx > axis)).sum())
    assert rows[k_l - 1]["Area"] == pytest.approx(half_l, rel=0.02)
    assert rows[k_r - 1]["Area"] == pytest.approx(half_r, rel=0.02)
    assert rows[k_l - 1]["Area"] + rows[k_r - 1]["Area"] + int(line.sum()) == int(union.sum())


# ---------------------------------------------------------------------------
# 5. 축척(mm)
# ---------------------------------------------------------------------------

LENGTH_KEYS = ("Perim.", "Major", "Minor", "Feret", "MinFeret", "RectL", "RectW")
RATIO_KEYS = ("Circ.", "AR", "Round", "Solidity")


def test_mm_결과는_px_결과에_mm_per_px_를_곱한_것과_같다(result):
    # SPEC 4.4: 길이 = px × (mm/px), 면적 = px × (mm/px)², 비율 지표는 단위가 없다.
    s = result["mm_per_px"]
    assert len(result["rows_mm"]) == len(result["rows_px"])
    for px, mm in zip(result["rows_px"], result["rows_mm"]):
        assert mm["Label"] == px["Label"]
        for key in LENGTH_KEYS:
            assert mm[key] == px[key] * s, key              # 곱셈 한 번이므로 한 비트까지 같습니다
        for key in RATIO_KEYS:
            assert mm[key] == px[key], key
        # 면적은 곱하는 순서((A·s)·s 와 A·(s·s))에 따라 끝자리 한 눈금이 달라질 수 있습니다.
        assert mm["Area"] == pytest.approx(px["Area"] * s ** 2, rel=1e-14)
        assert mm["Area"] == pytest.approx(px["Area"] * (25.4 / 600) ** 2, rel=1e-5)


def test_낟알_크기가_mm_로_맞게_나온다(scene, result):
    # (가) 반지름 60 × 30 px 타원은 600 dpi 에서 약 5.08 × 2.54 mm, 넓이 π·60·30 px² ≈ 10.13 mm².
    s = result["mm_per_px"]
    k = _label_of(result["labels"], scene["grains"]["g0"])
    row = result["rows_mm"][k - 1]
    assert row["Major"] == pytest.approx(2 * A * 25.4 / 600, rel=0.01)
    assert row["Minor"] == pytest.approx(2 * B * 25.4 / 600, rel=0.01)
    assert row["Area"] == pytest.approx(int(scene["grains"]["g0"].sum()) * s * s, rel=1e-12)
    assert row["Area"] == pytest.approx(math.pi * A * B * (25.4 / 600) ** 2, rel=0.005)


# ---------------------------------------------------------------------------
# 6. 범주 비율과 평균 색
# ---------------------------------------------------------------------------

def test_범주_비율의_분모는_계측한_면적과_같다(result):
    ratios, rows = result["ratios"], result["rows_px"]
    assert list(ratios) == [row["Label"] for row in rows]
    for row in rows:
        entry = ratios[row["Label"]]
        assert entry["area_px"] == row["Area"]
        assert sum(entry["counts"].values()) + entry["excluded_px"] == entry["area_px"]
        assert list(entry["counts"]) == ["투명부", "백색부"]
        for name, count in entry["counts"].items():
            assert entry["ratios_pct"][name] == count / entry["area_px"] * 100.0


def test_백색부_비율이_정답과_같다(scene, result):
    truth = scene["grains"]["g150"]
    k = _label_of(result["labels"], truth)
    entry = result["ratios"][k]
    n_chalk, n_all = int(scene["chalk"].sum()), int(truth.sum())
    assert entry["counts"] == {"투명부": n_all - n_chalk, "백색부": n_chalk}
    assert entry["ratios_pct"]["백색부"] == pytest.approx(100.0 * n_chalk / n_all, abs=1e-12)
    assert entry["excluded_px"] == 0
    for other, value in result["ratios"].items():
        if other != k:
            assert value["counts"]["백색부"] == 0


def test_메운_구멍의_픽셀은_배경_범주로_남아_비율의_합이_100_보다_작다(scene, result):
    # 구멍 메우기는 물체 마스크만 채웁니다. 그 픽셀의 색 범주는 여전히 '배경'이라서
    # 분모(물체 면적)에는 들어가고 어느 범주의 분자에도 들어가지 않습니다(ratio.py 의 약속).
    k = _label_of(result["labels"], scene["grains"]["g30"])
    entry = result["ratios"][k]
    n_hole = int(scene["hole"].sum())
    assert n_hole > 0 and entry["excluded_px"] == n_hole
    assert sum(entry["ratios_pct"].values()) == pytest.approx(100.0 * (1 - n_hole / entry["area_px"]))


def test_평균_색은_칠한_색에서_잡음_평균만큼만_다르다(scene, result):
    k = _label_of(result["labels"], scene["grains"]["g0"])
    color = result["colors"][k]
    assert color["area_px"] == int(scene["grains"]["g0"].sum())
    for key, value in zip("RGB", GRAIN):
        assert color[key] == pytest.approx(value, abs=0.2)
    # 평균 색도 잰 그대로입니다: 영상에서 직접 낸 평균과 같습니다.
    pixels = scene["rgb"][scene["grains"]["g0"]].astype(np.float64)
    assert color["R"] == pytest.approx(pixels[:, 0].mean(), abs=1e-9)


# ---------------------------------------------------------------------------
# 7. 다시 돌려도, 스레드 수를 바꿔도 한 비트까지 같다
# ---------------------------------------------------------------------------

def _same(a, b):
    assert a["dpi"] == b["dpi"] and a["mm_per_px"] == b["mm_per_px"]
    assert a["samples"] == b["samples"] and a["names"] == b["names"]
    for key in ("rgb", "cat", "raw_mask", "mask", "labels"):
        assert a[key].dtype == b[key].dtype and a[key].tobytes() == b[key].tobytes(), key
    assert a["rows_px"] == b["rows_px"] and a["rows_mm"] == b["rows_mm"]
    assert a["ratios"] == b["ratios"] and a["colors"] == b["colors"]
    assert a["split_info"]["split_labels"] == b["split_info"]["split_labels"]


def test_같은_입력을_두_번_돌리면_한_비트까지_같다(scan_path, result):
    _same(result, run_pipeline(scan_path))


@pytest.mark.parametrize("workers, chunk_rows", [(1, None), (4, 1), (3, 37), (8, 5000)])
def test_스레드_수와_줄_묶음을_바꿔도_한_비트까지_같다(scan_path, result, workers, chunk_rows):
    _same(result, run_pipeline(scan_path, workers=workers, chunk_rows=chunk_rows))


def test_OpenCV_스레드_수를_바꿔도_한_비트까지_같다(scan_path, result):
    before = cv2.getNumThreads()
    try:
        cv2.setNumThreads(1)
        one = run_pipeline(scan_path)
        cv2.setNumThreads(4)
        four = run_pipeline(scan_path)
    finally:
        cv2.setNumThreads(before)
    _same(result, one)
    _same(result, four)


# ---------------------------------------------------------------------------
# 8. 분리를 켜고 끄는 것, 물체가 없는 영상, 메모리 배치가 다른 배열
# ---------------------------------------------------------------------------

def test_분리를_켜도_혼자_있는_낟알의_계측값은_한_비트도_바뀌지_않는다(scene, result):
    # 분리를 끈 흐름(후처리한 마스크를 바로 계측)과 견줍니다. 'Label' 만 다를 수 있습니다.
    plain = measure_objects(result["mask"])
    assert len(plain) == len(ISOLATED) + 2
    by_box = {(r["BX"], r["BY"], r["Width"], r["Height"]): r for r in plain}
    for name, *_ in ISOLATED:
        k = _label_of(result["labels"], scene["grains"][name])
        row = dict(result["rows_px"][k - 1])
        other = dict(by_box[(row["BX"], row["BY"], row["Width"], row["Height"])])
        row.pop("Label")
        other.pop("Label")
        assert row == other, name


def _flow(rgb, samples, **post):
    cat, names = classify_by_samples(rgb, samples)
    mask = postprocess(mask_from_labels(cat, names), **post)
    labels = split_touching(mask)
    return cat, names, labels, measure_objects(labels > 0, mm_per_px=25.4 / 600)


def test_물체가_없는_영상은_끝까지_빈_결과로_흐른다():
    black = np.zeros((60, 80, 3), dtype=np.uint8)
    samples = {"배경": (0, 0, 0), "투명부": GRAIN}
    cat, names, labels, rows = _flow(black, samples, **POSTPROCESS_DEFAULTS["종자"])
    assert rows == [] and labels.shape == (60, 80) and not labels.any()
    assert category_ratios(cat, names, labels) == {}
    assert mean_color(black, labels) == {}


def test_영상_전체가_물체이면_종자_기본값에서는_빠지고_가장자리_제외를_끄면_하나다():
    full = np.empty((60, 80, 3), dtype=np.uint8)
    full[...] = GRAIN
    samples = {"배경": (0, 0, 0), "투명부": GRAIN}
    assert _flow(full, samples, **POSTPROCESS_DEFAULTS["종자"])[3] == []
    cat, names, labels, rows = _flow(full, samples, min_area=50, fill=True, exclude_edges=False)
    assert len(rows) == 1
    assert rows[0]["Area"] == pytest.approx(60 * 80 * (25.4 / 600) ** 2, rel=1e-12)
    assert category_ratios(cat, names, labels)[1]["ratios_pct"] == {"투명부": 100.0}


def test_배경_범주_이름이_없으면_영상_전체를_물체로_만들지_않고_예외를_낸다():
    img = np.zeros((20, 20, 3), dtype=np.uint8)
    cat, names = classify_by_samples(img, {"background": (0, 0, 0), "투명부": GRAIN})
    with pytest.raises(ValueError):
        mask_from_labels(cat, names)                       # 기본 배경 이름은 '배경'
    assert not mask_from_labels(cat, names, background="background").any()


def test_메모리_배치가_다른_입력도_같은_결과다(scene):
    # 잘라 낸 뷰, 포트란 순서, 읽기 전용 배열을 흐름 전체에 넣어도 연속 배열과 같은 결과여야 합니다.
    part = np.ascontiguousarray(scene["rgb"][60:500, 60:800])
    samples = {"배경": BG, "투명부": GRAIN, "백색부": CHALK}
    post = POSTPROCESS_DEFAULTS["종자"]
    ref = _flow(part, samples, **post)
    assert len(ref[3]) >= 5
    view = scene["rgb"][60:500, 60:800]                    # 연속이 아닌 뷰
    fortran = np.asfortranarray(part)
    frozen = part.copy()
    frozen.setflags(write=False)
    for other in (view, fortran, frozen):
        got = _flow(other, samples, **post)
        assert got[0].tobytes() == ref[0].tobytes() and got[1] == ref[1]
        assert got[2].tobytes() == ref[2].tobytes() and got[3] == ref[3]
        assert mean_color(other, got[2]) == mean_color(part, ref[2])
    assert np.array_equal(view, part), "입력 영상이 바뀌었습니다"


# ---------------------------------------------------------------------------
# 9. 세 알 묶음(검증 보고 I-01): 낟알 사이에 갇힌 배경
# ---------------------------------------------------------------------------

def _three_grain_cluster():
    """나란한 두 알과 그 끝을 가로지른 한 알. 세 알이 서로 맞닿아 가운데에 배경이 갇힙니다."""
    shape = (400, 400)
    g1 = _ellipse(200 - B + 2, 220, A, B, 90.0, shape)
    g2 = _ellipse(200 + B - 2, 220, A, B, 90.0, shape)
    g3 = _ellipse(200, 220 - A - B + 4, A, B, 0.0, shape)
    return g1, g2, g3


def test_세_알_묶음은_구멍_메우기를_끄면_셋으로_나뉜다():
    g1, g2, g3 = _three_grain_cluster()
    mask = postprocess(g1 | g2 | g3, min_area=50, fill=False, exclude_edges=True)
    rows = measure_objects(split_touching(mask) > 0)
    assert len(rows) == 3
    for row in rows:
        assert row["Area"] == pytest.approx(int(g1.sum()), rel=0.03)


def test_세_알_묶음은_종자_기본값에서도_셋으로_나뉘어야_한다():
    # 종자 기본값(구멍 메우기·가장자리 제외·최소 면적 켬)에 붙은 물체 분리를 켠 흐름.
    # 분리를 먼저 하고 구멍은 라벨이 하나뿐일 때만 채우므로, 세 알 사이의 틈은 메워지지 않습니다.
    g1, g2, g3 = _three_grain_cluster()
    gap = fill_holes(g1 | g2 | g3) & ~(g1 | g2 | g3)
    assert gap.sum() > 0
    seg = separate_objects(g1 | g2 | g3, "종자", {"split": True})
    rows = measure_labels(seg["labels"])
    assert len(rows) == 3
    for row in rows:
        assert row["Area"] == pytest.approx(int(g1.sum()), rel=0.03)
    assert not seg["labels"][gap].any()
    assert rows == measure_objects(seg["labels"] > 0)


def test_예전_순서_postprocess_뒤_split_은_세_알_사이의_틈을_메워_낟알을_합친다():
    # 현상을 고정하는 시험입니다(검증 보고 I-01). postprocess 는 마스크 전체의 구멍을 메우므로
    # 갇힌 틈이 물체가 되고, 분리는 그 덩어리를 셋으로 나누지 못합니다(이 시험을 쓸 때 2개).
    # 분리를 할 때는 plantimg.pipeline 의 흐름을 쓰십시오. 이 동작이 바뀌면 이 시험과 README 를 함께 고칩니다.
    g1, g2, g3 = _three_grain_cluster()
    gap = fill_holes(g1 | g2 | g3) & ~(g1 | g2 | g3)
    labels = split_touching(postprocess(g1 | g2 | g3, **POSTPROCESS_DEFAULTS["종자"]))
    rows = measure_objects(labels > 0)
    assert len(rows) < 3
    assert (labels[gap] > 0).all(), "틈이 물체에 들어가 있어야 합니다(현상)"
    assert max(row["Area"] for row in rows) > 1.5 * int(g1.sum())


# ---------------------------------------------------------------------------
# 10. 한 함수로 묶은 흐름(plantimg.pipeline.analyze_image)
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def result_new(result):
    """같은 영상·같은 표본·같은 축척으로 analyze_image(종자 기본값 + 분리 켬)를 돌립니다."""
    return analyze_image(result["rgb"], result["samples"], mm_per_px=result["mm_per_px"],
                         recipe="종자", settings={"split": True})


def test_묶은_흐름은_이_장면에서_예전_흐름과_한_비트까지_같다(result, result_new):
    # 이 장면에는 갇힌 틈도, 테두리 낟알과 맞닿은 안쪽 낟알도 없으므로 두 순서의 결과가 같아야 합니다.
    assert np.array_equal(result_new["labels"], result["labels"])
    assert result_new["rows"] == result["rows_mm"]
    assert result_new["ratios"] == result["ratios"]
    assert result_new["colors"] == result["colors"]
    assert np.array_equal(result_new["category_labels"], result["cat"])
    assert result_new["unit"] == "mm"


def test_묶은_흐름의_주의_표시와_뺀_물체는_장면의_정답과_같다(scene, result_new):
    labels = result_new["labels"]
    split_names = {n for n, *_ in PAIR_SIDE + PAIR_END}
    for name, *_ in ISOLATED + PAIR_SIDE + PAIR_END:
        k = _label_of(labels, scene["grains"][name])
        assert result_new["objects"][k - 1]["flags"] == (["split"] if name in split_names else []), name
    for name, *_ in PAIR_SIDE + PAIR_END:
        k = _label_of(labels, scene["grains"][name])
        assert len(result_new["objects"][k - 1]["siblings"]) == 1
    excluded = result_new["excluded"]
    assert [e["reason"] for e in excluded] == ["edge", "edge"]
    for e, (name, *_) in zip(sorted(excluded, key=lambda e: e["bbox"][0]), EDGE):
        assert e["area_px"] == int(scene["grains"][name].sum()), name
    counts = result_new["counts"]
    assert counts["specks_removed"] == len(SPECKS)
    assert counts["speck_px"] == int(scene["specks"].sum())
    assert counts["holes_filled"] == 1 and counts["holes_filled_px"] == int(scene["hole"].sum())


def test_묶은_흐름의_분석_조건(result, result_new):
    import json
    cond = json.loads(json.dumps(result_new["conditions"], ensure_ascii=False))
    assert cond["scale"]["mm_per_px"] == result["mm_per_px"]
    assert cond["objects"]["split"] is True and cond["objects"]["recipe"] == "종자"
    assert cond["segmentation"]["samples"] == {
        name: [list(c) for c in colors] for name, colors in result["samples"].items()
    }


# ---------------------------------------------------------------------------
# 11. 두 순서가 달라지는 장면: 네 변의 밝은 띠(검증 보고 G-01)
# ---------------------------------------------------------------------------

def test_네_변에_밝은_띠가_있어도_묶은_흐름은_안쪽_낟알_10개를_그대로_낸다(scene):
    rgb = scene["rgb"].copy()
    w = 6
    rgb[:w] = rgb[-w:] = (240, 240, 235)
    rgb[:, :w] = rgb[:, -w:] = (240, 240, 235)
    samples = {"배경": BG, "투명부": GRAIN, "백색부": CHALK}
    framed = analyze_image(rgb, samples, recipe="종자", settings={"split": True})
    plain = analyze_image(scene["rgb"], samples, recipe="종자", settings={"split": True})
    assert len(framed["rows"]) == N_GRAINS_EXPECTED
    assert np.array_equal(framed["labels"], plain["labels"])
    assert np.array_equal(framed["labels"] > 0, plain["labels"] > 0)
    assert all(e["reason"] == "edge" for e in framed["excluded"])


# ---------------------------------------------------------------------------
# 12. 사용자 결정(2026-12-08) D1·D2·D4·D5 를 이 장면에서 확인
# ---------------------------------------------------------------------------

def test_D4_600dpi_PNG_축척에서는_mm2_기본값이_49_9998_px_로_바뀌어_예전과_같다(result, result_new):
    from plantimg.pipeline import DEFAULT_MIN_AREA_MM2
    used = result_new["conditions"]["objects"]["min_area_used"]
    # 손계산: 50 × (25.4/600)² ÷ (25.4/599.9988)² = 50 × (599.9988/600)² = 49.9998 px(가장 큰 잡티 49 px 는 빠짐)
    assert used["unit"] == "mm2" and used["value"] == DEFAULT_MIN_AREA_MM2 and used["source"] == "기본값(mm²)"
    assert used["px_equivalent"] == pytest.approx(50 * (result["dpi"][0] / 600) ** 2, rel=1e-12)
    assert max(w * h for _, _, w, h in SPECKS) == 49 < used["px_equivalent"] < 50
    assert result_new["counts"]["specks_removed"] == len(SPECKS)
    assert np.array_equal(result_new["labels"], result["labels"])          # 예전 흐름(50 px)과 같은 물체


def test_D5_공개_API_의_analyze_image_로도_같은_결과다(result, result_new):
    from plantimg.api import analyze_image as public
    again = public(result["rgb"], result["samples"], mm_per_px=result["mm_per_px"], recipe="종자",
                   settings={"split": True})
    assert np.array_equal(again["labels"], result_new["labels"]) and again["rows"] == result_new["rows"]


def test_D2_맞닿은_쌍뿐인_장면에는_분리_의심이_없다(result_new):
    split_objects = [o for o in result_new["objects"] if "split" in o["flags"]]
    assert len(split_objects) == len(PAIR_SIDE) + len(PAIR_END)
    for o in result_new["objects"]:
        assert "split_suspect" not in o["flags"]
        assert (o["outer_boundary_share"] is None) == ("split" not in o["flags"])
    assert "split_suspect" not in [w["code"] for w in result_new["warnings"]]


def test_D1_배경_백색부_중간색이_투명부로_가는_경고와_이_장면의_근거(scene, result_new):
    # 검정 배경과 백색부를 섞은 회색이 투명부(누런색)에 더 가깝습니다(표본색만으로 정해지는 성질).
    # 이 장면의 백색부는 낟알 한가운데(테두리에서 19 px 넘게 안쪽)에만 있어 배경과 백색부 사이에 낀 투명부는 0개여야 합니다.
    codes = [w["code"] for w in result_new["warnings"]]
    assert codes == ["edge_midtone_category"]
    w = result_new["warnings"][0]
    d = w["details"]
    assert d["category"] == "투명부" and {p["from"] for p in d["pairs"]} == {"백색부"}
    assert d["category_px_in_band_near_from"] == 0
    assert 0 < d["category_px_in_band"] < d["category_px_in_objects"]
    # 이 사진의 근거(사용자 결정 V-D1-01, 정의는 독립 검증 VI-01 뒤의 EDGE_EVIDENCE_KEY)가 0 이라 level 'info',
    # banner ''(QA 그림의 주의 줄에 넣지 않고 화면에서만 '알림'). 예전에는 banner "흐린 테두리가 '투명부' 범주로 잡힐 수
    # 있습니다"(40자 이하, cp949)를 기대했습니다(독립 검증 VI-03).
    assert d[EDGE_EVIDENCE_KEY] == 0
    assert (w["level"], w["banner"]) == ("info", "")
    assert "'투명부'" in w["message"] and "'백색부'" in w["message"] and "보정하지 않았습니다" in w["advice"]
    assert result_new["conditions"]["warnings"] == [{"code": c, "message": x["message"]}
                                                    for c, x in zip(codes, result_new["warnings"])]
    # 경고는 결과표에 들어가지 않고 값은 그대로입니다(예전 흐름과 한 비트까지 같음은 10절에서 봅니다).
    assert set(result_new["rows"][0]) == set(measure_labels(result_new["labels"])[0])


def test_축척이_없으면_no_scale_경고(scene):
    samples = {"배경": BG, "투명부": GRAIN, "백색부": CHALK}
    r = analyze_image(scene["rgb"], samples, recipe="종자", settings={"split": True})
    # 순서: 축척 없음 → 흐린 테두리 중간색(→ 분리 의심). 단위가 바뀌는 주의라 맨 앞입니다.
    assert [w["code"] for w in r["warnings"]] == ["no_scale", "edge_midtone_category"]
    assert [c["code"] for c in r["conditions"]["warnings"]] == ["no_scale", "edge_midtone_category"]
    assert r["warnings"][0]["banner"] == "축척 없음: 길이·면적이 px 단위입니다"
    assert r["conditions"]["objects"]["min_area_used"] == {"value": 50, "unit": "px", "px_equivalent": 50,
                                                           "source": "기본값(px, 축척 없음)"}
