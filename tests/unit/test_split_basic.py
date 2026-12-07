"""plantimg.split 의 기본 약속을 확인합니다(입력 다루기, 라벨 번호, 분리 정보, 거리 지도).

기대값은 구현에서 베끼지 않고 정의에서 나옵니다: 번호 매기기와 8-연결 성분은 여기 있는 순수
파이썬 너비 우선 탐색으로, 거리 지도는 모든 배경 픽셀까지의 거리를 직접 재는 방법으로 구합니다.
"""

from collections import deque

import numpy as np
import pytest

from plantimg import split as sp


# ---------------------------------------------------------------------------
# 독립적인(무식한) 기준 계산
# ---------------------------------------------------------------------------
def brute_label(binary):
    """8-연결 성분에 훑는 순서(위에서 아래, 왼쪽에서 오른쪽)로 번호를 붙입니다. 순수 파이썬."""
    binary = np.asarray(binary).astype(bool)
    h, w = binary.shape
    out = np.zeros((h, w), dtype=np.int32)
    n = 0
    for y in range(h):
        for x in range(w):
            if binary[y, x] and out[y, x] == 0:
                n += 1
                out[y, x] = n
                queue = deque([(y, x)])
                while queue:
                    cy, cx = queue.popleft()
                    for dy in (-1, 0, 1):
                        for dx in (-1, 0, 1):
                            ny, nx = cy + dy, cx + dx
                            if 0 <= ny < h and 0 <= nx < w and binary[ny, nx] and out[ny, nx] == 0:
                                out[ny, nx] = n
                                queue.append((ny, nx))
    return out, n


def brute_edm(binary):
    """물체 픽셀마다 가장 가까운 배경 픽셀까지의 거리. 영상 바깥은 배경이 아닙니다."""
    binary = np.asarray(binary).astype(bool)
    by, bx = np.nonzero(~binary)
    out = np.zeros(binary.shape, dtype=np.float32)
    for y, x in zip(*np.nonzero(binary)):
        d2 = (by - y) ** 2 + (bx - x) ** 2          # 정수 제곱 거리
        out[y, x] = np.sqrt(np.float32(d2.min()))
    return out


def ellipse(shape, cy, cx, a, b, deg):
    yy, xx = np.mgrid[0:shape[0], 0:shape[1]]
    t = np.deg2rad(deg)
    u = (xx - cx) * np.cos(t) + (yy - cy) * np.sin(t)
    v = -(xx - cx) * np.sin(t) + (yy - cy) * np.cos(t)
    return (u / a) ** 2 + (v / b) ** 2 <= 1.0


def scene():
    """한 알 둘, 맞닿은 한 쌍, 세 알 한 줄, 가장자리에 걸린 알이 섞인 영상."""
    shape = (230, 330)
    m = np.zeros(shape, bool)
    m |= ellipse(shape, 40, 250, 40, 17, 15)                                     # 한 알
    m |= ellipse(shape, 45, 60, 22, 22, 0)                                       # 둥근 한 알
    m |= ellipse(shape, 110, 60, 36, 15, 0) | ellipse(shape, 110, 129, 36, 15, 0)  # 끝과 끝으로 맞닿은 쌍
    for k in range(3):                                                           # 세 알 한 줄
        m |= ellipse(shape, 180, 60 + k * 57, 30, 13, 0)
    m |= ellipse(shape, 229, 300, 30, 14, 90)                                    # 아래 가장자리에 걸린 알
    return m


# ---------------------------------------------------------------------------
# 입력과 출력의 꼴
# ---------------------------------------------------------------------------
def test_returns_int32_labels_same_shape():
    m = scene()
    labels = sp.split_touching(m)
    assert isinstance(labels, np.ndarray)
    assert labels.dtype == np.int32
    assert labels.shape == m.shape
    assert labels.min() == 0
    assert not (labels[~m] != 0).any()          # 배경에는 라벨이 없습니다


def test_split_touching_is_thin_wrapper():
    m = scene()
    labels, info = sp.split_touching_info(m)
    assert np.array_equal(sp.split_touching(m), labels)
    assert set(info) >= {"n_labels", "n_parents", "parent", "n_parts", "is_split", "split_labels",
                         "n_line_pixels", "n_rejected_cuts"}


@pytest.mark.parametrize("convert", [
    lambda m: m,
    lambda m: m.astype(np.uint8),
    lambda m: m.astype(np.uint8) * 255,
    lambda m: m.astype(np.int64) * 7,
    lambda m: m.astype(np.float32) * 0.25,
    lambda m: np.asfortranarray(m),
    lambda m: m.tolist(),
], ids=["bool", "uint8_01", "uint8_255", "int64", "float32", "fortran", "list"])
def test_mask_types_give_same_result(convert):
    m = scene()
    expected = sp.split_touching(m)
    assert np.array_equal(sp.split_touching(convert(m)), expected)


def test_non_contiguous_view_and_input_not_modified():
    m = scene()
    wide = np.zeros((m.shape[0], m.shape[1] * 2), bool)
    wide[:, ::2] = m
    view = wide[:, ::2]
    assert not view.flags["C_CONTIGUOUS"]
    before = view.copy()
    assert np.array_equal(sp.split_touching(view), sp.split_touching(m))
    assert np.array_equal(view, before)
    u8 = m.astype(np.uint8)
    keep = u8.copy()
    sp.split_touching(u8)
    assert np.array_equal(u8, keep)


@pytest.mark.parametrize("bad", [np.zeros(5, bool), np.zeros((3, 4, 3), np.uint8), np.array(1)])
def test_not_2d_raises(bad):
    with pytest.raises(ValueError):
        sp.split_touching(bad)
    with pytest.raises(ValueError):
        sp.split_touching_info(bad)


@pytest.mark.parametrize("shape", [(0, 0), (0, 5), (4, 0)])
def test_empty_array(shape):
    labels, info = sp.split_touching_info(np.zeros(shape, bool))
    assert labels.shape == shape and labels.dtype == np.int32
    assert info["n_labels"] == 0 and info["split_labels"] == []


def test_all_background_and_all_foreground():
    labels, info = sp.split_touching_info(np.zeros((7, 9), bool))
    assert labels.dtype == np.int32 and not labels.any()
    assert info["n_labels"] == 0 and info["n_parents"] == 0
    assert len(info["parent"]) == 1 and len(info["is_split"]) == 1

    # 배경이 하나도 없는 영상: 나눌 근거(배경까지의 거리)가 없으므로 한 덩어리 그대로입니다.
    labels, info = sp.split_touching_info(np.ones((7, 9), bool))
    assert (labels == 1).all()
    assert info["n_labels"] == 1 and info["n_parts"].tolist() == [0, 1]


def test_single_pixels_and_tiny_blobs():
    m = np.zeros((12, 14), bool)
    m[1, 1] = True                  # 한 픽셀
    m[4, 3:5] = True                # 두 픽셀
    m[7:9, 8:10] = True             # 2x2
    m[0, 13] = True                 # 모서리의 한 픽셀
    m[10:12, 0:3] = True            # 가장자리에 붙은 2x3
    labels, info = sp.split_touching_info(m)
    expected, n = brute_label(m)
    assert n == 5
    assert np.array_equal(labels, expected)
    assert info["split_labels"] == []


# ---------------------------------------------------------------------------
# 라벨 번호와 8-연결 성분
# ---------------------------------------------------------------------------
def _check_one_to_one_and_order(labels):
    """(labels > 0) 의 8-연결 성분이 라벨과 일대일이고, 번호가 훑는 순서인지 확인합니다."""
    expected, n = brute_label(labels > 0)
    assert labels.max() == n
    # 훑는 순서로 번호를 붙인 독립 계산과 배열 전체가 같으면 일대일이면서 번호 순서도 맞습니다.
    assert np.array_equal(labels, expected)


def test_labels_are_components_of_foreground_in_scan_order():
    m = scene()
    labels, info = sp.split_touching_info(m)
    _check_one_to_one_and_order(labels)
    # 한 알 2 + 쌍 2 + 세 알 3 + 가장자리 1
    assert info["n_labels"] == labels.max() == 8
    assert info["n_parents"] == 5


def test_scan_order_when_split_piece_comes_before_other_blob():
    """나뉜 조각이 다른 덩어리보다 먼저 나오는 배치에서도 번호는 처음 만나는 픽셀 순서여야 합니다."""
    shape = (120, 260)
    m = np.zeros(shape, bool)
    # 세로로 이어진 쌍(위 조각이 가장 먼저, 아래 조각은 오른쪽 덩어리보다 나중에 시작)
    m |= ellipse(shape, 30, 40, 14, 26, 0) | ellipse(shape, 81, 40, 14, 26, 0)
    m |= ellipse(shape, 40, 150, 30, 12, 0)                       # 중간 높이에서 시작하는 한 알
    m |= ellipse(shape, 16, 220, 20, 9, 0)                        # 쌍의 위 조각보다 늦게, 한 알보다 먼저
    # 처음 만나는 줄: 쌍의 위 조각 y=4, 오른쪽 작은 알 y=7, 가운데 알 y=28, 쌍의 아래 조각 y=56 근처
    labels, info = sp.split_touching_info(m)
    _check_one_to_one_and_order(labels)
    assert info["n_labels"] == 4
    firsts = [int(np.flatnonzero(labels.ravel() == k)[0]) for k in range(1, 5)]
    assert firsts == sorted(firsts)
    # 쌍의 두 조각은 번호 1 과 4 가 됩니다(사이에 다른 두 알이 먼저 시작합니다).
    assert info["split_labels"] == [1, 4]


def test_diagonal_contact_is_one_blob_and_result_stays_separated():
    """모서리로만 닿은 두 네모는 8-연결로 한 덩어리입니다. 나눈 결과는 8-이웃으로도 닿지 않아야 합니다."""
    m = np.zeros((40, 40), bool)
    m[4:18, 4:18] = True
    m[18:34, 18:34] = True
    _, n_before = brute_label(m)
    assert n_before == 1
    labels, info = sp.split_touching_info(m)
    _check_one_to_one_and_order(labels)
    assert info["n_parents"] == 1
    assert info["n_labels"] == 2                     # 한 점으로 이어진 목은 끊깁니다
    assert info["n_line_pixels"] <= 2                # 끊는 데 든 픽셀은 모서리의 한두 개뿐입니다
    assert abs(int((labels == 1).sum()) - 14 * 14) <= 2
    assert abs(int((labels == 2).sum()) - 16 * 16) <= 2


# ---------------------------------------------------------------------------
# 분리 정보
# ---------------------------------------------------------------------------
def test_info_tells_which_labels_came_from_a_split():
    m = scene()
    labels, info = sp.split_touching_info(m)
    n = info["n_labels"]
    assert len(info["parent"]) == len(info["n_parts"]) == len(info["is_split"]) == n + 1
    assert info["parent"].dtype == np.int32 and info["n_parts"].dtype == np.int32
    assert info["is_split"].dtype == bool
    assert info["parent"][0] == 0 and info["n_parts"][0] == 0 and not info["is_split"][0]

    parents, n_parents = brute_label(m)             # 나누기 전 덩어리(훑는 순서 번호)
    assert info["n_parents"] == n_parents
    for label in range(1, n + 1):
        inside = np.unique(parents[labels == label])
        assert inside.tolist() == [int(info["parent"][label])]      # 라벨은 원래 덩어리 하나에서 나옵니다
    counts = np.bincount(info["parent"][1:], minlength=n_parents + 1)
    assert np.array_equal(info["n_parts"][1:], counts[info["parent"][1:]])
    assert np.array_equal(info["is_split"], info["n_parts"] > 1)
    assert info["split_labels"] == np.flatnonzero(info["is_split"]).tolist()
    # 쌍에서 2개, 세 알에서 3개가 분리로 생긴 라벨입니다.
    assert len(info["split_labels"]) == 5
    assert sorted(counts[counts > 1].tolist()) == [2, 3]
    assert info["n_line_pixels"] == int((m & (labels == 0)).sum()) > 0


def test_unsplit_objects_are_pixel_identical_to_input():
    m = scene()
    labels, info = sp.split_touching_info(m)
    parents, _ = brute_label(m)
    for label in range(1, info["n_labels"] + 1):
        if not info["is_split"][label]:
            assert np.array_equal(labels == label, parents == info["parent"][label])
    # 경계선으로 빠진 픽셀은 나뉜 덩어리 안에만 있습니다.
    lost = m & (labels == 0)
    split_parents = set(info["parent"][info["split_labels"]].tolist())
    assert set(np.unique(parents[lost]).tolist()) <= split_parents


def test_result_does_not_depend_on_position_in_image():
    """같은 영상을 큰 영상 안 어디에 놓아도(가장자리에 닿지 않게) 결과가 같아야 합니다."""
    m = scene()[:215]                                # 가장자리에 걸린 알은 뺍니다
    m[-2:] = False
    base = sp.split_touching(m)
    for oy, ox in [(3, 5), (40, 1), (17, 90)]:
        big = np.zeros((m.shape[0] + 60, m.shape[1] + 120), bool)
        big[oy:oy + m.shape[0], ox:ox + m.shape[1]] = m
        got = sp.split_touching(big)
        assert np.array_equal(got[oy:oy + m.shape[0], ox:ox + m.shape[1]], base)
        assert int((got > 0).sum()) == int((base > 0).sum())


def test_many_small_specks_keep_their_own_labels():
    rng = np.random.default_rng(3)
    m = np.zeros((120, 160), bool)
    m[rng.integers(0, 120, 300), rng.integers(0, 160, 300)] = True
    labels, info = sp.split_touching_info(m)
    expected, n = brute_label(m)
    # 폭이 3픽셀도 안 되는 부스러기는 나누지 않으므로 8-연결 성분 그대로입니다.
    assert np.array_equal(labels, expected)
    assert info["n_labels"] == n and info["split_labels"] == []


def test_invariants_on_random_masks():
    """아무 마스크에서나 지켜야 할 약속을 난수 모양 30개로 확인합니다."""
    rng = np.random.default_rng(2026)
    n_split_cases = 0
    for trial in range(30):
        shape = (int(rng.integers(20, 90)), int(rng.integers(20, 110)))
        m = np.zeros(shape, bool)
        for _ in range(int(rng.integers(1, 9))):
            m |= ellipse(shape, rng.uniform(0, shape[0]), rng.uniform(0, shape[1]),
                         rng.uniform(2, 25), rng.uniform(2, 13), rng.uniform(0, 180))
        if trial % 3 == 1:
            m |= rng.random(shape) < 0.03                       # 잡티
        if trial % 3 == 2:
            m &= rng.random(shape) > 0.03                       # 구멍
        labels, info = sp.split_touching_info(m)
        _check_one_to_one_and_order(labels)
        assert not (labels[~m] > 0).any()
        parents, n_parents = brute_label(m)
        assert info["n_parents"] == n_parents and info["n_labels"] >= n_parents
        for label in range(1, info["n_labels"] + 1):
            inside = np.unique(parents[labels == label])
            assert inside.tolist() == [int(info["parent"][label])]
            if not info["is_split"][label]:
                assert np.array_equal(labels == label, parents == inside[0])
        # 배경으로 바뀐 픽셀 가운데 라벨 하나에만 닿은 것은 없습니다(그런 픽셀은 그 라벨에 돌려줍니다).
        lost = m & (labels == 0)
        assert info["n_line_pixels"] == int(lost.sum())
        padded = np.pad(labels, 1)
        for y, x in zip(*np.nonzero(lost)):
            near = padded[y:y + 3, x:x + 3].ravel()
            assert len(set(near[near > 0].tolist())) != 1
        # 끊는 선 확인은 조각을 합치기만 합니다(새로 끊지 않습니다).
        plain, plain_info = sp._split(m, check_cuts=False)
        assert info["n_labels"] <= plain_info["n_labels"]
        assert not ((plain > 0) & (labels == 0)).any()
        n_split_cases += bool(info["split_labels"])
    assert n_split_cases >= 5                                   # 실제로 나뉘는 경우가 섞여 있어야 합니다


# ---------------------------------------------------------------------------
# 거리 지도
# ---------------------------------------------------------------------------
def test_edm_is_exact_euclidean_and_border_is_not_background():
    rng = np.random.default_rng(42)
    for _ in range(6):
        shape = (int(rng.integers(8, 30)), int(rng.integers(8, 34)))
        m = np.zeros(shape, bool)
        for _ in range(3):
            m |= ellipse(shape, rng.uniform(0, shape[0]), rng.uniform(0, shape[1]),
                         rng.uniform(3, 14), rng.uniform(2, 9), rng.uniform(0, 180))
        if m.all() or not m.any():
            continue
        got = sp._exact_edm(m)
        assert got.dtype == np.float32
        assert np.array_equal(got, brute_edm(m))    # float32 비트까지 같아야 합니다

    # 영상 바깥은 배경이 아닙니다: 왼쪽 열만 배경이면 거리는 열 번호와 같습니다.
    m = np.ones((5, 9), bool)
    m[:, 0] = False
    assert np.array_equal(sp._exact_edm(m), np.tile(np.arange(9, dtype=np.float32), (5, 1)))


def test_edm_known_values():
    """손으로 셀 수 있는 값: 7x7 네모의 한가운데는 4, 모서리 픽셀은 1."""
    m = np.zeros((11, 11), bool)
    m[2:9, 2:9] = True
    e = sp._exact_edm(m)
    assert e[5, 5] == 4 and e[2, 2] == 1 and e[3, 3] == 2 and e[5, 2] == 1
    # 마름모 꼴에서 대각선 거리: (5,5) 에서 가장 가까운 배경이 대각선 방향 한 칸이면 sqrt(2)
    d = np.zeros((7, 7), bool)
    d[2:5, 2:5] = True
    d[1, 3] = d[5, 3] = d[3, 1] = d[3, 5] = True
    assert sp._exact_edm(d)[3, 3] == np.float32(np.sqrt(np.float32(5)))   # 가장 가까운 배경 (1,2): 2²+1²


def test_blob_touching_image_border_is_not_split_by_the_border():
    """영상 가장자리에 잘린 타원은 한 덩어리로 남습니다(가장자리를 배경으로 치면 달라질 수 있는 경우)."""
    shape = (90, 200)
    for cy in (0, 20, 89):
        m = ellipse(shape, cy, 100, 80, 34, 0)
        labels, info = sp.split_touching_info(m)
        assert info["n_labels"] == 1
        assert np.array_equal(labels > 0, m)


# ---------------------------------------------------------------------------
# 넓히기 표(makeFateTable)의 성질
# ---------------------------------------------------------------------------
def test_fate_table_properties():
    table = sp._FATE_TABLE
    assert table.shape == (256,)
    assert table[0] == 0                              # 채워진 이웃이 없으면 채우지 않습니다
    # 이웃 비트: 1 = 위, 2 = 오른쪽 위, 4 = 오른쪽, 8 = 오른쪽 아래, 16 = 아래, 32 = 왼쪽 아래, 64 = 왼쪽, 128 = 왼쪽 위
    assert table[16] == 1 << 0                        # 아래만 채워져 있으면 위쪽(방향 0)으로만 넓힙니다
    assert table[1] == 1 << 4                         # 위만 채워져 있으면 아래쪽(방향 4)으로만
    assert table[1 | 16] == 0                         # 위와 아래가 따로 채워져 있으면 두 덩어리 사이: 선
    assert table[4 | 64] == 0                         # 왼쪽과 오른쪽
    assert table[2 | 32] == 0                         # 대각선으로 마주 본 두 모서리
    assert table[1 | 2 | 4] != 0                      # 이어진 한 무리(위, 오른쪽 위, 오른쪽)는 채웁니다
    assert table[1 | 4] != 0                          # 위와 오른쪽은 모서리로 이어진 한 무리로 봅니다
    assert table[255] == 255                          # 사방이 채워져 있으면 어느 방향 차례에든 채웁니다
