"""후처리(잡티 제거, 구멍 메우기, 가장자리 물체 제외) 시험(SPEC 5.3).

기대값은 손으로 그린 작은 마스크와, 이 파일 안의 무식한 방법(파이썬 너비 우선 탐색)에서 나옵니다.
"""

from collections import deque

import numpy as np
import pytest

from plantimg.segment import (
    POSTPROCESS_DEFAULTS,
    SPLIT_TOUCHING_DEFAULTS,
    exclude_edge_objects,
    fill_holes,
    postprocess,
    remove_small,
)

N8 = [(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)]
N4 = [(-1, 0), (1, 0), (0, -1), (0, 1)]


def grid(text):
    """'#' 이 물체, '.' 이 배경인 그림을 bool 배열로 바꿉니다."""
    rows = [line.strip() for line in text.strip().splitlines()]
    return np.array([[ch == "#" for ch in row] for row in rows], dtype=bool)


def components(binary, neighbours):
    """True 인 픽셀의 연결 성분 목록(성분마다 (y, x) 목록)."""
    height, width = binary.shape
    seen = np.zeros_like(binary, dtype=bool)
    out = []
    for y in range(height):
        for x in range(width):
            if not binary[y, x] or seen[y, x]:
                continue
            queue = deque([(y, x)])
            seen[y, x] = True
            pixels = []
            while queue:
                cy, cx = queue.popleft()
                pixels.append((cy, cx))
                for dy, dx in neighbours:
                    ny, nx = cy + dy, cx + dx
                    if 0 <= ny < height and 0 <= nx < width and binary[ny, nx] and not seen[ny, nx]:
                        seen[ny, nx] = True
                        queue.append((ny, nx))
            out.append(pixels)
    return out


def on_border(pixels, shape):
    return any(y == 0 or x == 0 or y == shape[0] - 1 or x == shape[1] - 1 for y, x in pixels)


def remove_small_brute(mask, min_area):
    out = np.zeros_like(mask)
    for pixels in components(mask, N8):
        if len(pixels) >= min_area:
            for y, x in pixels:
                out[y, x] = True
    return out


def fill_holes_brute(mask):
    out = mask.copy()
    for pixels in components(~mask, N4):
        if not on_border(pixels, mask.shape):
            for y, x in pixels:
                out[y, x] = True
    return out


def exclude_edges_brute(mask):
    out = np.zeros_like(mask)
    for pixels in components(mask, N8):
        if not on_border(pixels, mask.shape):
            for y, x in pixels:
                out[y, x] = True
    return out


@pytest.mark.parametrize("seed,density", [(0, 0.35), (1, 0.5), (2, 0.62), (3, 0.8)])
def test_random_masks_match_brute_force(seed, density):
    rng = np.random.default_rng(seed)
    mask = rng.random((37, 45)) < density
    for min_area in (0, 1, 2, 3, 7, 30):
        assert np.array_equal(remove_small(mask, min_area), remove_small_brute(mask, min_area)), min_area
    assert np.array_equal(fill_holes(mask), fill_holes_brute(mask))
    assert np.array_equal(exclude_edge_objects(mask), exclude_edges_brute(mask))
    want = exclude_edges_brute(remove_small_brute(fill_holes_brute(mask), 6))
    assert np.array_equal(postprocess(mask, min_area=6, fill=True, exclude_edges=True), want)


# ---------------------------------------------------------------------------
# 잡티 제거
# ---------------------------------------------------------------------------

def test_remove_small_boundary_value():
    mask = grid("""
        ..........
        .##...###.
        .##...##..
        ..........
        .#........
        ..#.......
        ..........
    """)
    # 왼쪽 위 4픽셀, 오른쪽 위 5픽셀, 아래 대각선으로 이어진 2픽셀(8-연결이라 한 조각).
    assert [len(p) for p in components(mask, N8)] == [4, 5, 2]
    assert np.array_equal(remove_small(mask, 0), mask)
    assert np.array_equal(remove_small(mask, 1), mask)
    assert np.array_equal(remove_small(mask, 2), mask)                 # 넓이 2 는 min_area 2 에서 남습니다
    assert remove_small(mask, 3).sum() == 9                            # 대각선 2픽셀만 지워짐
    assert remove_small(mask, 4).sum() == 9                            # 넓이 4 = min_area → 남김
    assert remove_small(mask, 5).sum() == 5                            # 넓이 4 < 5 → 지움, 넓이 5 는 남김
    assert remove_small(mask, 4.5).sum() == 5
    assert remove_small(mask, 6).sum() == 0
    kept = remove_small(mask, 5)
    assert kept[1, 6] and not kept[1, 1]


def test_remove_small_counts_pixels_not_filled_area():
    ring = grid("""
        .......
        .#####.
        .#...#.
        .#...#.
        .#####.
        .......
    """)
    assert ring.sum() == 14
    assert remove_small(ring, 14).sum() == 14
    assert remove_small(ring, 15).sum() == 0        # 구멍(6픽셀)은 넓이에 넣지 않습니다


def test_remove_small_input_handling():
    mask = grid("""
        #..
        ...
        .##
    """)
    as_uint8 = mask.astype(np.uint8) * 255
    before = as_uint8.copy()
    out = remove_small(as_uint8, 2)
    assert out.dtype == np.bool_ and out.tolist() == [[False] * 3, [False] * 3, [False, True, True]]
    assert np.array_equal(as_uint8, before)                            # 입력은 그대로
    assert remove_small(mask, 0) is not mask
    with pytest.raises(ValueError):
        remove_small(mask, -1)
    with pytest.raises(ValueError):
        remove_small(np.zeros((2, 2, 2), dtype=bool), 1)
    assert remove_small(np.zeros((0, 3), dtype=bool), 5).shape == (0, 3)


# ---------------------------------------------------------------------------
# 구멍 메우기
# ---------------------------------------------------------------------------

def test_fill_simple_hole_and_leave_open_notch():
    mask = grid("""
        .........
        .#####...
        .#...#...
        .#...#...
        .#####...
        .........
    """)
    filled = fill_holes(mask)
    assert filled.sum() == 20 and filled[2:4, 2:5].all()
    # 한쪽이 트인 ㄷ 모양은 구멍이 아닙니다.
    notch = mask.copy()
    notch[2, 5] = False
    assert np.array_equal(fill_holes(notch), notch)


def test_hole_touching_the_image_border_is_not_filled():
    mask = grid("""
        #####....
        #...#....
        #...#....
        #####....
        .........
    """)
    assert fill_holes(mask)[1:3, 1:4].all()                 # 물체가 테두리에 닿아도 구멍이 닫혀 있으면 채움
    cut = grid("""
        #...#....
        #...#....
        #####....
        .........
    """)
    assert np.array_equal(fill_holes(cut), cut)             # 구멍이 영상 테두리로 트여 있으면 채우지 않음
    side = grid("""
        .........
        ..####...
        .....#...
        ..####...
        .........
    """)
    assert np.array_equal(fill_holes(side), side)


def test_nested_holes_are_all_filled():
    mask = grid("""
        ...........
        .#########.
        .#.......#.
        .#.#####.#.
        .#.#...#.#.
        .#.#.#.#.#.
        .#.#...#.#.
        .#.#####.#.
        .#.......#.
        .#########.
        ...........
    """)
    filled = fill_holes(mask)
    assert filled[1:10, 1:10].all() and filled.sum() == 81


def test_diagonal_object_ring_closes_a_hole_but_a_4_connected_gap_opens_it():
    diamond = grid("""
        .....
        ..#..
        .#.#.
        ..#..
        .....
    """)
    # 물체는 8-연결(대각선으로 이어진 고리), 배경은 4-연결이므로 가운데는 갇힌 구멍입니다.
    want = diamond.copy()
    want[2, 2] = True
    assert np.array_equal(fill_holes(diamond), want)
    gap = grid("""
        .......
        .#####.
        .#...#.
        .#...#.
        .##.##.
        .......
    """)
    assert np.array_equal(fill_holes(gap), gap)             # 한 픽셀 틈(상하좌우로 통함)이 있으면 구멍이 아님


def test_fill_holes_trivial_masks():
    assert fill_holes(np.ones((4, 5), dtype=bool)).all()
    assert not fill_holes(np.zeros((4, 5), dtype=bool)).any()
    assert fill_holes(np.zeros((0, 5), dtype=bool)).shape == (0, 5)
    frame = np.ones((5, 6), dtype=bool)
    frame[1:4, 1:5] = False
    assert fill_holes(frame).all()
    before = frame.copy()
    fill_holes(frame)
    assert np.array_equal(frame, before)


# ---------------------------------------------------------------------------
# 가장자리 물체 제외
# ---------------------------------------------------------------------------

def test_exclude_objects_touching_each_side():
    mask = grid("""
        ..#.......
        ..#.....##
        ..........
        #...##....
        #...##....
        ..........
        .......#..
        .......#..
    """)
    out = exclude_edge_objects(mask)
    assert out.sum() == 4 and out[3:5, 4:6].all()


def test_object_one_pixel_from_the_edge_is_kept_and_diagonal_contact_counts():
    near = grid("""
        .....
        .###.
        .###.
        .....
    """)
    assert np.array_equal(exclude_edge_objects(near), near)
    diagonal = grid("""
        #....
        .##..
        .##..
        .....
    """)
    assert not exclude_edge_objects(diagonal).any()         # 모서리 픽셀과 대각선으로 이어져 한 물체


def test_object_inside_an_edge_touching_ring_is_kept():
    mask = grid("""
        #######..
        #.....#..
        #.###.#..
        #.###.#..
        #.....#..
        #######..
        .........
    """)
    out = exclude_edge_objects(mask)
    assert out.sum() == 6 and out[2:4, 2:5].all()


def test_exclude_edges_trivial_masks():
    assert not exclude_edge_objects(np.ones((4, 5), dtype=bool)).any()
    assert not exclude_edge_objects(np.zeros((4, 5), dtype=bool)).any()
    assert exclude_edge_objects(np.zeros((3, 0), dtype=bool)).shape == (3, 0)
    assert not exclude_edge_objects(np.ones((1, 1), dtype=bool)).any()


# ---------------------------------------------------------------------------
# postprocess 와 레시피 기본값
# ---------------------------------------------------------------------------

def test_postprocess_fills_before_judging_size():
    ring = grid("""
        .........
        .#####...
        .#...#...
        .#...#...
        .#####...
        .........
    """)
    assert ring.sum() == 14
    # 구멍을 먼저 메우므로 넓이 20 으로 판정됩니다.
    assert postprocess(ring, min_area=18, fill=True).sum() == 20
    assert postprocess(ring, min_area=18, fill=False).sum() == 0
    assert postprocess(ring, min_area=21, fill=True).sum() == 0


def test_postprocess_default_is_a_copy_and_options_work():
    mask = grid("""
        #........
        ...###...
        ...#.#...
        ...###...
        ........#
    """)
    out = postprocess(mask)
    assert np.array_equal(out, mask) and out is not mask and not np.shares_memory(out, mask)
    assert postprocess(mask, exclude_edges=True).sum() == 8
    assert postprocess(mask, fill=True).sum() == 11
    assert postprocess(mask, min_area=2).sum() == 8
    assert postprocess(mask, min_area=None).sum() == 10
    with pytest.raises(ValueError):
        postprocess(mask, min_area=-3)
    assert postprocess(mask.astype(np.uint8)).dtype == np.bool_


def test_recipe_defaults_follow_spec_table():
    assert set(POSTPROCESS_DEFAULTS) == {"종자", "잎", "줄기 단면"}
    # SPEC 5.3 의 표: 잡티 제거는 셋 다 켬.
    assert all(POSTPROCESS_DEFAULTS[k]["min_area"] > 1 for k in POSTPROCESS_DEFAULTS)
    # 구멍 메우기: 종자 켬, 잎 선택(기본 끔), 줄기 단면 끔.
    assert POSTPROCESS_DEFAULTS["종자"]["fill"] is True
    assert POSTPROCESS_DEFAULTS["잎"]["fill"] is False
    assert POSTPROCESS_DEFAULTS["줄기 단면"]["fill"] is False
    # 가장자리 물체 제외: 종자 켬, 잎·줄기 단면 끔.
    assert POSTPROCESS_DEFAULTS["종자"]["exclude_edges"] is True
    assert POSTPROCESS_DEFAULTS["잎"]["exclude_edges"] is False
    assert POSTPROCESS_DEFAULTS["줄기 단면"]["exclude_edges"] is False
    # 붙은 물체 분리: 종자 선택(기본 끔), 잎·줄기 단면 끔.
    assert SPLIT_TOUCHING_DEFAULTS == {"종자": False, "잎": False, "줄기 단면": False}

    rng = np.random.default_rng(4)
    mask = rng.random((30, 30)) < 0.6
    for name, options in POSTPROCESS_DEFAULTS.items():
        assert set(options) == {"min_area", "fill", "exclude_edges"}
        out = postprocess(mask, **options)
        want = fill_holes_brute(mask) if options["fill"] else mask
        want = remove_small_brute(want, options["min_area"])
        if options["exclude_edges"]:
            want = exclude_edges_brute(want)
        assert np.array_equal(out, want), name
