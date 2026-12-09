"""plantimg/app/viewer.py: 타일 피라미드, 타일 JPEG, 윤곽 2진 꼴, 번호 자리(PHASE4_PLAN 3·13장).

합성 현미 장면(tools/phase3_qa.make_seed_scan, 1100×1600)을 plantimg.api.analyze_image 로 나눈 라벨과 작은 손 장면을
씁니다. 기대값은 정의에서 직접 계산합니다(피라미드는 cv2.resize INTER_AREA 그대로, 번호 자리는 모든 픽셀 쌍의
정수 제곱 거리로 찾은 값).
"""

import importlib.util
import os
import struct

import cv2
import numpy as np
import pytest
from scipy import ndimage

from plantimg.api import analyze_image
from plantimg.app import viewer as V

from plantimg.measure import outline_polygons     # 가짜로 바꿔 쓰지 않습니다(검증 V-TQ-05)

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def load_tool():
    spec = importlib.util.spec_from_file_location("phase3_qa_tool_for_viewer",
                                                  os.path.join(ROOT, "tools", "phase3_qa.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def seed():
    rgb, _ = load_tool().make_seed_scan()
    res = analyze_image(rgb, auto=True, mm_per_px=25.4 / 600, settings={"split": True})
    return rgb, res["labels"]


# ---------------------------------------------------------------------------
# 타일 피라미드
# ---------------------------------------------------------------------------

def test_pyramid_shapes_match_plan_table():
    assert V.pyramid_shapes(14000, 9900) == [(14000, 9900), (7000, 4950), (3500, 2475), (1750, 1238), (875, 619),
                                             (438, 310)]
    assert V.pyramid_shapes(1100, 1600) == [(1100, 1600), (550, 800), (275, 400)]
    assert V.pyramid_shapes(512, 512) == [(512, 512)]
    assert V.pyramid_shapes(513, 10) == [(513, 10), (257, 5)]
    assert V.pyramid_shapes(1, 1) == [(1, 1)]
    with pytest.raises(ValueError):
        V.pyramid_shapes(0, 10)


def test_levels_are_inter_area_halves_of_previous_level():
    rng = np.random.default_rng(7)
    img = rng.integers(0, 256, size=(1201, 1537, 3), dtype=np.uint8)
    levels = V.build_pyramid(img)
    assert levels[0] is img
    assert [lv.shape[:2] for lv in levels] == V.pyramid_shapes(1201, 1537)
    for prev, cur in zip(levels, levels[1:]):
        h, w = (prev.shape[0] + 1) // 2, (prev.shape[1] + 1) // 2
        assert np.array_equal(cur, cv2.resize(prev, (w, h), interpolation=cv2.INTER_AREA))
        assert cur.dtype == np.uint8 and cur.shape[2] == 3
    gray = V.build_pyramid(img[..., 0])
    assert gray[-1].ndim == 2 and len(gray) == len(levels)
    with pytest.raises(ValueError):
        V.build_pyramid(img.astype(np.uint16))
    with pytest.raises(ValueError):
        V.build_pyramid(np.zeros((4, 4, 4), np.uint8))


def test_tiles_level0_are_crops_and_edges_are_smaller(seed):
    rgb, _ = seed
    levels = V.build_pyramid(rgb)
    info = V.pyramid_info(levels)
    assert [(d["level"], d["width"], d["height"], d["cols"], d["rows"]) for d in info] == [
        (0, 1600, 1100, 4, 3), (1, 800, 550, 2, 2), (2, 400, 275, 1, 1)]
    assert info[1]["scale_x"] == 2.0 and info[2]["scale_y"] == 1100 / 275 and info[0]["tile_size"] == 512
    for ty in range(3):
        for tx in range(4):
            t = V.get_tile(levels, 0, tx, ty)
            assert np.array_equal(t, rgb[ty * 512:(ty + 1) * 512, tx * 512:(tx + 1) * 512])
    assert V.get_tile(levels, 0, 3, 2).shape == (1100 - 1024, 1600 - 1536, 3)
    assert V.get_tile(levels, 0, 0, 0).shape == (512, 512, 3)
    assert V.get_tile(levels, 1, 1, 1).shape == (550 - 512, 800 - 512, 3)
    expected1 = cv2.resize(rgb, (800, 550), interpolation=cv2.INTER_AREA)
    assert np.array_equal(V.get_tile(levels, 1, 1, 0), expected1[0:512, 512:800])
    assert np.array_equal(V.get_tile(levels, 2, 0, 0), cv2.resize(expected1, (400, 275), interpolation=cv2.INTER_AREA))


def test_pyramid_info_from_shapes_uses_exact_scale():
    info = V.pyramid_info(V.pyramid_shapes(14000, 9900))
    assert len(info) == 6
    assert info[5]["width"] == 310 and info[5]["height"] == 438 and info[5]["cols"] == 1 and info[5]["rows"] == 1
    assert info[5]["scale_x"] == 9900 / 310 and info[5]["scale_y"] == 14000 / 438
    assert info[0]["cols"] == 20 and info[0]["rows"] == 28


def test_tile_out_of_range():
    levels = V.build_pyramid(np.zeros((600, 700, 3), np.uint8))
    for args in ((2, 0, 0), (-1, 0, 0), (0, 2, 0), (0, 0, 2), (0, -1, 0), (1, 1, 0), ("a", 0, 0)):
        with pytest.raises(V.TileRangeError):
            V.get_tile(levels, *args)
    assert issubclass(V.TileRangeError, ValueError)


# ---------------------------------------------------------------------------
# 타일 JPEG
# ---------------------------------------------------------------------------

def decode_rgb(data):
    bgr = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    return cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)


def test_jpeg_keeps_rgb_order_and_quality():
    tile = np.zeros((64, 96, 3), np.uint8)
    tile[:, :32] = (200, 30, 30)        # 왼쪽 빨강, 가운데 초록, 오른쪽 파랑
    tile[:, 32:64, 1] = 180
    tile[:, 64:, 2] = 220
    data = V.encode_jpeg(tile)
    assert data[:2] == b"\xff\xd8" and data[-2:] == b"\xff\xd9"
    back = decode_rgb(data)
    assert back.shape == tile.shape
    assert np.abs(back.astype(int) - tile.astype(int))[4:-4, 4:28].max() <= 12
    left = back[8:56, 4:28].reshape(-1, 3).mean(axis=0)
    assert left[0] > 150 and left[2] < 80                       # RGB→BGR 를 빼먹으면 파랑이 됨
    rng = np.random.default_rng(1)
    noisy = rng.integers(0, 256, size=(128, 128, 3), dtype=np.uint8)
    assert len(V.encode_jpeg(noisy, 30)) < len(V.encode_jpeg(noisy, 85)) < len(V.encode_jpeg(noisy, 100))
    assert V.JPEG_QUALITY == 85


def test_tile_jpeg_of_seed_scene_is_close_to_tile(seed):
    rgb, _ = seed
    levels = V.build_pyramid(rgb)
    data = V.tile_jpeg(levels, 0, 1, 1)
    back = decode_rgb(data).astype(int)
    tile = V.get_tile(levels, 0, 1, 1).astype(int)
    assert back.shape == tile.shape and np.abs(back - tile).mean() < 3.0
    gray = V.encode_jpeg(rgb[:100, :100, 0])
    assert cv2.imdecode(np.frombuffer(gray, np.uint8), cv2.IMREAD_UNCHANGED).ndim == 2


def test_jpeg_bad_input():
    with pytest.raises(ValueError):
        V.encode_jpeg(np.zeros((4, 4, 3), np.float32))
    with pytest.raises(ValueError):
        V.encode_jpeg(np.zeros((0, 4, 3), np.uint8))
    with pytest.raises(ValueError):
        V.encode_jpeg(np.zeros((4, 4, 3), np.uint8), quality=0)


# ---------------------------------------------------------------------------
# 윤곽 2진 꼴
# ---------------------------------------------------------------------------

def test_outline_bytes_layout_for_one_pixel_object():
    labels = np.zeros((5, 6), np.int32)
    labels[2, 3] = 7
    polys = outline_polygons(labels)
    xs, ys = polys[7]
    assert sorted(zip(xs.tolist(), ys.tolist())) == [(3, 2), (3, 3), (4, 2), (4, 3)]
    data = V.encode_outlines(polys)
    expected = b"PLO1" + struct.pack("<I", 1) + struct.pack("<IIii", 7, 4, int(xs[0]), int(ys[0]))
    for k in range(1, 4):
        expected += struct.pack("<hh", int(xs[k] - xs[k - 1]), int(ys[k] - ys[k - 1]))
    assert data == expected and len(data) == 8 + 16 + 3 * 4


def test_outline_roundtrip_seed_scene(seed):
    _, labels = seed
    polys = outline_polygons(labels)
    assert sorted(polys) == list(range(1, 41))
    data = V.encode_outlines(polys)
    back = V.decode_outlines(data)
    assert sorted(back) == sorted(polys)
    for k, (xs, ys) in polys.items():
        bx, by = back[k]
        assert bx.dtype == np.int32 and by.dtype == np.int32
        assert np.array_equal(bx, xs) and np.array_equal(by, ys)
    n_vertices = sum(len(v[0]) for v in polys.values())
    assert len(data) == 8 + 16 * 40 + 4 * (n_vertices - 40)       # 넓은 걸음 없음


def test_outline_wide_steps_use_i32_escape():
    xs = np.array([0, 32767, 32767, -1, -1, 40000, 40000 - 32768, 0], np.int64)
    ys = np.array([0, 0, -32767, -32767, 70000, 70000, 0, 0], np.int64)
    polys = {3: (xs, ys), 1: (np.array([5]), np.array([-6])), 2: (np.array([2 ** 31 - 1, -2 ** 31]), np.array([0, 0]))}
    data = V.encode_outlines(polys)
    back = V.decode_outlines(data)
    assert list(back) == [1, 2, 3]
    for k in polys:
        assert np.array_equal(back[k][0], polys[k][0]) and np.array_equal(back[k][1], polys[k][1])
    # 물체 1: 꼭짓점 하나(걸음 없음). 물체 2: 차이 −(2^32−1) 은 넓은 걸음(절대 좌표).
    # 물체 3 의 걸음: 보통(32767, 0), 보통(0, −32767), 넓음(차이 −32768 → 절대 (−1, −32767)), …, 끝은 보통(−7232, 0)
    off = 8 + 16
    assert struct.unpack_from("<IIii", data, off) == (2, 2, 2 ** 31 - 1, 0)
    off += 16
    assert struct.unpack_from("<hhii", data, off) == (-32768, 0, -2 ** 31, 0)
    off += 12
    assert struct.unpack_from("<IIii", data, off) == (3, 8, 0, 0)
    off += 16
    assert struct.unpack_from("<hh", data, off) == (32767, 0)
    assert struct.unpack_from("<hh", data, off + 4) == (0, -32767)
    assert struct.unpack_from("<hhii", data, off + 8) == (-32768, 0, -1, -32767)
    assert struct.unpack_from("<hhii", data, off + 20) == (-32768, 0, -1, 70000)
    assert struct.unpack_from("<hh", data, len(data) - 4) == (-7232, 0)
    assert len(data) == 8 + 16 + (16 + 12) + (16 + 4 * 3 + 12 * 4)
    assert V.encode_outlines({}) == b"PLO1" + struct.pack("<I", 0)
    assert V.decode_outlines(V.encode_outlines({})) == {}


def test_outline_decode_errors():
    good = V.encode_outlines({1: (np.array([0, 1, 1, 0]), np.array([0, 0, 1, 1]))})
    for bad in (b"PLO2" + good[4:], good[:-1], good + b"\x00", good[:20], b"PL"):
        with pytest.raises(ValueError):
            V.decode_outlines(bad)
    with pytest.raises(ValueError):
        V.encode_outlines({1: (np.array([], np.int32), np.array([], np.int32))})
    with pytest.raises(ValueError):
        V.encode_outlines({1: (np.array([1, 2]), np.array([1]))})
    with pytest.raises(ValueError):
        V.encode_outlines({-1: (np.array([1]), np.array([1]))})
    with pytest.raises(ValueError):
        V.encode_outlines({1: (np.array([2 ** 31]), np.array([0]))})


# ---------------------------------------------------------------------------
# 번호 자리, 경계 상자, 넓이
# ---------------------------------------------------------------------------

def brute_anchor(obj):
    """정의 그대로: 물체 픽셀마다 물체 아닌 픽셀(배열 밖 한 줄 포함)까지의 정수 제곱 거리 최솟값, 그 최댓값의 래스터 첫 픽셀."""
    pad = np.pad(obj, 1)
    by, bx = np.nonzero(~pad)
    best, where = -1, None
    for y, x in zip(*np.nonzero(pad)):                 # np.nonzero 는 래스터 순서
        d = int(((by - y) ** 2 + (bx - x) ** 2).min())
        if d > best:
            best, where = d, (int(x) - 1, int(y) - 1)
    return where


def test_anchor_matches_brute_force_on_random_shapes():
    rng = np.random.default_rng(20261209)
    for _ in range(300):
        h, w = (int(v) for v in rng.integers(1, 24, size=2))
        obj = rng.random((h, w)) < rng.uniform(0.3, 1.0)
        if not obj.any():
            continue
        assert V.label_anchor(obj) == brute_anchor(obj)


def test_anchor_ties_take_raster_first():
    assert V.label_anchor(np.ones((4, 6), bool)) == (1, 1)        # 가운데 2×4 가 모두 거리 2: 첫 줄의 왼쪽
    assert V.label_anchor(np.ones((1, 5), bool)) == (0, 0)
    ring = np.ones((9, 9), bool)
    ring[3:6, 3:6] = False                                           # 구멍: 구멍 가장자리도 경계
    x, y = V.label_anchor(ring)
    assert ring[y, x] and (x, y) == brute_anchor(ring)
    with pytest.raises(ValueError):
        V.label_anchor(np.zeros((3, 3), bool))


def test_object_geometry_seed_scene(seed):
    _, labels = seed
    geo = V.object_geometry(labels)
    assert [g["label"] for g in geo] == list(range(1, 41))
    counts = np.bincount(labels.ravel())
    slices = ndimage.find_objects(labels)
    polys = outline_polygons(labels)
    for g in geo:
        k = g["label"]
        sy, sx = slices[k - 1]
        assert g["bbox"] == [sx.start, sy.start, sx.stop - sx.start, sy.stop - sy.start]
        assert g["area_px"] == int(counts[k])
        ax, ay = g["anchor"]
        assert ax % 1 == 0.5 and ay % 1 == 0.5
        assert labels[int(ay), int(ax)] == k                       # 번호 자리는 물체 안
        crop = labels[sy, sx] == k
        assert (int(ax) - sx.start, int(ay) - sy.start) == V.label_anchor(crop)
        xs, ys = polys[k]                                            # 윤곽과 같은 라벨: 경계 상자 = 꼭짓점 범위
        assert [xs.min(), ys.min(), xs.max() - xs.min(), ys.max() - ys.min()] == g["bbox"]
    for g in geo[:5]:                                                # 몇 개는 정의 그대로 다시 찾아 봄(느림)
        x, y, w, h = g["bbox"]
        bx, by = brute_anchor(labels[y:y + h, x:x + w] == g["label"])
        assert g["anchor"] == [x + bx + 0.5, y + by + 0.5]


def test_object_geometry_touching_objects_and_big_numbers():
    labels = np.zeros((7, 12), np.int64)
    labels[1:6, 1:6] = 5
    labels[1:6, 6:11] = 2_000_000                                     # 맞닿은 물체: 서로가 경계
    geo = V.object_geometry(labels)
    assert [g["label"] for g in geo] == [5, 2_000_000]
    assert geo[0]["bbox"] == [1, 1, 5, 5] and geo[0]["area_px"] == 25 and geo[0]["anchor"] == [3.5, 3.5]
    assert geo[1]["bbox"] == [6, 1, 5, 5] and geo[1]["anchor"] == [8.5, 3.5]
    assert V.object_geometry(np.zeros((4, 4), np.int32)) == []
    assert V.object_geometry(np.zeros((0, 4), np.int32)) == []
    with pytest.raises(ValueError):
        V.object_geometry(-np.ones((2, 2), np.int32))
    with pytest.raises(ValueError):
        V.object_geometry(np.zeros((2, 2), np.float32))
    with pytest.raises(ValueError):
        V.object_geometry(np.zeros((2, 2, 2), np.int32))
