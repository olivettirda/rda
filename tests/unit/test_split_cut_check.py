"""끊는 선 확인(ImageJ 에는 없는 단계)과 동시 호출의 회귀 시험입니다(2차 검증에서 나온 문제).

- 세 원이 서로 겹친 덩어리가 한 물체로 합쳐지던 문제(명세 대조 검증 S-01)
- 두 알 사이에 낀 가는 조각이 두 알을 한 물체로 잇던 문제(split 검증 S-01)
- 여러 스레드에서 부르면 경고 필터가 바뀌던 문제(S-02)
- 구멍이 셋 이상 남은 한 알이 나뉘던 문제(S-03)
- 끝이 겹친 채 각을 이룬(V 자) 쌍을 못 나누는 한계의 기록(S-08)
- 영상 테두리에 잘린 맞닿은 쌍이 안 나뉘던 문제(S-09)
- 셋째 조각까지 넣은 볼록껍질 때문에 물결 잡음 쌍의 한 알이 길이 방향으로 갈리고, 구멍 난 콩팥 모양
  한 알이 쪼개지던 문제(V3-01, V3-02, V3-03)

기대값의 출처
- 몇 개로 나뉘어야 하는지는 합성할 때 놓은 알의 수에서 나옵니다(원의 중심이 서로 다른 라벨에 있는지).
- 넓이는 '가장 가까운 중심' 또는 '거울선'으로 마스크 픽셀을 나눠 센 값(기하로 정한 목)과 견줍니다.
- 입력 마스크는 모두 이 파일 안에서 numpy 로 다시 만듭니다(검증자가 저장한 .npy 와 같은 픽셀인지
  만들 때 확인했습니다). 'ImageJ 규칙 그대로는 나눈다' 같은 전제는 check_cuts=False 경로로 확인합니다.
- V 자 쌍의 '나뉘지 않는 칸'은 검증자가 따로 잰 표(t3_vshape)를 옮긴 것입니다. 한계를 기록하는
  시험이므로, 그 칸이 나뉘게 되면(좋아진 것) 시험을 고쳐 주십시오.
"""

import subprocess
import sys
import warnings
from concurrent.futures import ThreadPoolExecutor

import cv2
import numpy as np
import pytest
from scipy import ndimage as ndi

from plantimg import split as sp

EIGHT = np.ones((3, 3), dtype=int)
TOLERANCE = 0.02


def implicit(shape, cy, cx, a, b, deg):
    """타원의 음함수 값((u/a)² + (v/b)²). 1 이하가 타원 안입니다(좌표는 픽셀 번호 그대로)."""
    yy, xx = np.mgrid[0:shape[0], 0:shape[1]]
    t = np.deg2rad(deg)
    u = (xx - cx) * np.cos(t) + (yy - cy) * np.sin(t)
    v = -(xx - cx) * np.sin(t) + (yy - cy) * np.cos(t)
    return (u / a) ** 2 + (v / b) ** 2


def ellipse(shape, cy, cx, a, b, deg):
    return implicit(shape, cy, cx, a, b, deg) <= 1.0


def _n_components(labels):
    return ndi.label(labels > 0, structure=EIGHT)[1]


def _check_parts_against_regions(labels, mask, regions):
    """라벨이 regions(기하로 정한 정답 영역)와 하나씩 짝지어지고 넓이가 2 % 안인지 봅니다."""
    assert labels.max() == len(regions), "라벨 %d개(기대 %d개)" % (labels.max(), len(regions))
    assert _n_components(labels) == len(regions)
    used = set()
    for region in regions:
        inside = labels[region]
        label = int(np.bincount(inside[inside > 0]).argmax())
        assert label not in used
        used.add(label)
        area, expected = int((labels == label).sum()), int(region.sum())
        assert abs(area - expected) <= TOLERANCE * expected, (area, expected)


# ---------------------------------------------------------------------------
# 명세 대조 검증 S-01: 세 원이 서로 겹친 덩어리
# ---------------------------------------------------------------------------
def three_circles(radius, overlap, fill):
    """반지름 radius 인 원 셋을 정삼각형으로 놓습니다. 이웃한 두 원은 overlap 픽셀 겹칩니다."""
    size = 6 * radius
    d = 2 * radius - overlap
    centres = [(2 * radius, 2 * radius), (2 * radius, 2 * radius + d),
               (2 * radius + d * np.sqrt(3) / 2, 2 * radius + d / 2)]           # (y, x)
    yy, xx = np.mgrid[0:size, 0:size]
    mask = np.zeros((size, size), bool)
    for cy, cx in centres:
        mask |= (xx + 0.5 - cx) ** 2 + (yy + 0.5 - cy) ** 2 <= radius ** 2
    if fill:
        mask = ndi.binary_fill_holes(mask)                     # 가운데 틈을 메운 경우(구멍 메우기 뒤)
    return mask, centres


@pytest.mark.parametrize("radius,overlap,fill", [
    (40, 12, False), (40, 18, False),                          # 겹침이 커서 가운데 틈이 처음부터 없음
    (40, 3, True), (30, 3, True), (25, 2, True), (60, 4, True),  # 틈을 메운 경우
])
def test_three_overlapping_circles_are_not_merged_into_one(radius, overlap, fill):
    mask, centres = three_circles(radius, overlap, fill)
    assert _n_components(mask) == 1
    labels, info = sp.split_touching_info(mask)
    centre_labels = {int(labels[int(cy), int(cx)]) for cy, cx in centres}
    assert 0 not in centre_labels and len(centre_labels) == 3, centre_labels
    # ImageJ 규칙은 가운데에 넷째 조각을 만듭니다. 이 구현도 그 조각을 남길 수 있으므로 3~4개로 봅니다.
    assert 3 <= info["n_labels"] <= 4
    disc = np.pi * radius ** 2
    assert np.bincount(labels.ravel())[1:].max() < 1.2 * disc   # 원 둘 이상이 한 라벨로 합쳐지지 않았습니다


@pytest.mark.parametrize("overlap", [1, 6])
def test_three_circles_around_an_open_gap_are_split_at_the_necks(overlap):
    """가운데 틈(구멍)이 남은 세 원은 셋으로 나뉘고, 넓이는 가장 가까운 중심으로 나눈 값과 2 % 안입니다."""
    mask, centres = three_circles(40, overlap, False)
    background = ndi.label(~mask)[0]
    cy, cx = np.mean(centres, axis=0).astype(int)
    assert background[cy, cx] > 0 and background[cy, cx] != background[0, 0]   # 가운데 틈은 막힌 구멍입니다
    yy, xx = np.mgrid[0:mask.shape[0], 0:mask.shape[1]]
    dist = np.stack([np.hypot(yy + 0.5 - cy, xx + 0.5 - cx) for cy, cx in centres])
    nearest = dist.argmin(axis=0)
    labels = sp.split_touching(mask)
    _check_parts_against_regions(labels, mask, [mask & (nearest == k) for k in range(3)])


def test_four_circles_with_filled_centre_keep_every_circle_apart():
    radius, overlap = 40, 3
    d = 2 * radius - overlap
    size = 2 * radius + d + 20
    yy, xx = np.mgrid[0:size, 0:size]
    centres = [(radius + 10 + i * d, radius + 10 + j * d) for i in (0, 1) for j in (0, 1)]
    mask = np.zeros((size, size), bool)
    for cy, cx in centres:
        mask |= (xx + 0.5 - cx) ** 2 + (yy + 0.5 - cy) ** 2 <= radius ** 2
    mask = ndi.binary_fill_holes(mask)
    labels = sp.split_touching(mask)
    centre_labels = {int(labels[int(cy), int(cx)]) for cy, cx in centres}
    assert 0 not in centre_labels and len(centre_labels) == 4


# ---------------------------------------------------------------------------
# split 검증 S-01: 두 알 사이에 낀 가는 조각
# ---------------------------------------------------------------------------
# 검증자가 찾은 가장 작은 예(sliver_min.npy): 반지름 10 인 두 원 사이를 울퉁불퉁한 20픽셀이 잇습니다.
_SLIVER_PATCH = np.array([
    [1, 1, 0, 1, 1, 1, 1, 0],
    [0, 1, 1, 1, 1, 0, 0, 1],
    [1, 1, 1, 1, 1, 0, 0, 1],
    [1, 0, 1, 1, 0, 0, 1, 1],
    [0, 1, 1, 1, 1, 1, 1, 1],
], dtype=bool)


def sliver_min():
    yy, xx = np.mgrid[0:25, 0:52]
    mask = ((xx - 12) ** 2 + (yy - 12) ** 2 <= 100) | ((xx - 39) ** 2 + (yy - 12) ** 2 <= 100)
    mask[10:15, 22:30] = _SLIVER_PATCH
    return mask


def test_sliver_between_two_circles_does_not_join_them():
    mask = sliver_min()
    assert _n_components(mask) == 1
    plain, plain_info = sp._split(mask, check_cuts=False)
    assert plain_info["n_labels"] == 3                         # 전제: ImageJ 규칙은 원, 가는 조각, 원
    edm = ndi.distance_transform_edt(mask)
    middle = plain == plain[12, 25] if plain[12, 25] else plain == np.unique(plain[10:15, 22:30])[-1]
    assert edm[middle].max() < sp._MIN_PIECE_HALF_WIDTH        # 전제: 가운데 조각은 부스러기입니다
    labels, info = sp.split_touching_info(mask)
    assert labels[12, 12] > 0 and labels[12, 39] > 0
    assert labels[12, 12] != labels[12, 39]
    assert info["n_labels"] == 2                               # 가는 조각은 한쪽 원에만 붙습니다
    assert not ((plain > 0) & (labels == 0)).any()             # 새로 끊은 곳은 없습니다


# 같은 검증 방법(t3_sliver_min.py)을 다시 돌려 찾은 예: 가운데 조각 가운데 하나는 부스러기가 아니라
# 반폭 2 픽셀짜리 조각이고, 두 원 어느 쪽과 따로 보아도 '돌기'처럼 얕은 선으로 이어집니다.
_BRIDGE_PATCH = np.array([
    [0, 1, 1, 1, 1, 1, 1, 0],
    [0, 1, 1, 1, 0, 1, 1, 0],
    [1, 1, 1, 1, 1, 1, 1, 1],
    [1, 0, 1, 0, 0, 1, 1, 1],
    [0, 1, 0, 0, 1, 1, 1, 0],
], dtype=bool)


def test_small_piece_between_two_circles_joins_only_one_of_them():
    yy, xx = np.mgrid[0:25, 0:52]
    left = (xx - 12) ** 2 + (yy - 12) ** 2 <= 100
    right = (xx - 39) ** 2 + (yy - 12) ** 2 <= 100
    mask = left | right
    mask[10:15, 22:30] = _BRIDGE_PATCH
    assert _n_components(mask) == 1
    plain, plain_info = sp._split(mask, check_cuts=False)
    edm = ndi.distance_transform_edt(mask)
    middle = [v for v in range(1, plain_info["n_labels"] + 1) if v not in (plain[12, 12], plain[12, 39])]
    # 전제: ImageJ 규칙은 원 둘과 가운데 조각들로 가르고, 가운데에 부스러기가 아닌 조각이 있습니다
    assert plain[12, 12] != plain[12, 39] and middle
    assert max(edm[plain == v].max() for v in middle) >= sp._MIN_PIECE_HALF_WIDTH
    labels, info = sp.split_touching_info(mask)
    assert labels[12, 12] > 0 and labels[12, 39] > 0
    assert labels[12, 12] != labels[12, 39]
    assert info["n_labels"] == 2
    # 다리는 한쪽에만 붙습니다. 원 둘(정의: 원 안의 픽셀)은 다리가 놓인 10~14행 밖에서는 한 픽셀도
    # 잃지 않고, 그 다섯 줄에서는 끊는 선이 지나는 곳(줄마다 많아야 한두 픽셀)만 잃습니다.
    neck_rows = np.zeros(mask.shape, dtype=bool)
    neck_rows[10:15] = True
    for circle, at in ((left, (12, 12)), (right, (12, 39))):
        mine = labels == labels[at]
        assert not (circle & ~neck_rows & ~mine).any()
        assert (circle & ~mine).sum() <= 10
        assert mine.sum() <= circle.sum() + (mask & ~left & ~right).sum()


def bridged_pair(gap, width, seed):
    """가로로 누운 두 낟알(300 dpi, 반축 29.5 x 17.5)을 gap 픽셀 띄우고 폭 width 의 울퉁불퉁한 다리로 잇습니다."""
    a, b = 29.5, 17.5
    shape = (int(2 * b + 24), int(4 * a + gap + 24))
    cy = shape[0] / 2 + 0.3
    cx1 = a + 10.2
    cx2 = cx1 + 2 * a + gap
    g1, g2 = ellipse(shape, cy, cx1, a, b, 0), ellipse(shape, cy, cx2, a, b, 0)
    mask = g1 | g2
    row = int(cy)
    cols = np.flatnonzero(~mask[row] & (np.arange(shape[1]) > cx1) & (np.arange(shape[1]) < cx2))
    mask[row - width // 2: row - width // 2 + width, cols.min() - 1:cols.max() + 2] = True
    box = (slice(row - width // 2 - 1, row - width // 2 + width + 1), slice(cols.min() - 1, cols.max() + 2))
    rng = np.random.default_rng(seed)
    flip = rng.random(mask[box].shape) < 0.3
    mask[box] = mask[box] ^ (flip & ~(g1 | g2)[box])
    return mask, g1, g2


@pytest.mark.parametrize("gap,width,seed", [(4, 2, 19), (8, 2, 3), (8, 2, 13), (8, 3, 22)])
def test_two_grains_joined_by_a_ragged_bridge_stay_apart(gap, width, seed):
    """검증자의 울퉁불퉁한 다리 가운데 수정 전에 한 물체가 되던 경우들입니다(ImageJ 규칙은 둘로 가름)."""
    mask, g1, g2 = bridged_pair(gap, width, seed)
    assert _n_components(mask) == 1
    labels = sp.split_touching(mask)
    first = np.bincount(labels[g1]).argmax()
    second = np.bincount(labels[g2]).argmax()
    assert first > 0 and second > 0 and first != second


# ---------------------------------------------------------------------------
# S-02: 여러 스레드에서 동시에 부를 때
# ---------------------------------------------------------------------------
def _thread_masks():
    rng = np.random.default_rng(5)
    masks = []
    for k in range(12):
        shape = (90, 150)
        m = ellipse(shape, 45.3, 40.2, 29.5, 17.5, rng.uniform(0, 30))
        m |= ellipse(shape, 45.1 + rng.uniform(-6, 6), 96.0 + rng.uniform(-3, 3), 29.5, 17.5, rng.uniform(0, 180))
        edge = ndi.binary_dilation(m) ^ ndi.binary_erosion(m)
        masks.append(m ^ (edge & (rng.random(shape) < 0.2)))
    return masks


def test_concurrent_calls_match_serial_calls_and_leave_warning_filters_alone():
    masks = _thread_masks()
    serial = [sp.split_touching_info(m) for m in masks]
    filters_before = list(warnings.filters)

    def job(i):
        labels, info = sp.split_touching_info(masks[i % len(masks)])
        ref_labels, ref_info = serial[i % len(masks)]
        return (np.array_equal(labels, ref_labels) and info["split_labels"] == ref_info["split_labels"]
                and info["n_rejected_cuts"] == ref_info["n_rejected_cuts"])

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(job, range(96)))
    assert all(results)
    assert list(warnings.filters) == filters_before


def test_no_exception_when_warnings_are_errors_and_filter_is_narrow():
    """python -W error 에서도 예외가 없고, 가리는 경고는 skimage 의 그 문구 하나뿐인지 봅니다.

    고정 판(NumPy 2.4.6)에서는 그 경고가 실제로 나지 않으므로, 같은 문구의 경고를 skimage 모듈 이름으로
    직접 내어 필터가 가리는지, 다른 모듈 이름으로 내면 그대로 오류가 되는지 확인합니다.
    """
    code = "\n".join([
        "import warnings, numpy as np",
        "from plantimg import split as sp",
        "yy, xx = np.mgrid[0:40, 0:80]",
        "m = ((xx - 22) ** 2 / 400 + (yy - 20) ** 2 / 100 <= 1) | ((xx - 58) ** 2 / 400 + (yy - 20) ** 2 / 100 <= 1)",
        "assert sp.split_touching(m).max() == 2",
        "text = 'Setting the shape on a NumPy array has been deprecated in NumPy 2.5'",
        "warnings.warn_explicit(text, DeprecationWarning, 'grayreconstruct.py', 1,",
        "                       module='skimage.morphology.grayreconstruct')",
        "try:",
        "    warnings.warn_explicit(text, DeprecationWarning, 'other.py', 1, module='other_module')",
        "except DeprecationWarning:",
        "    print('OK')",
    ])
    root = str(__import__("pathlib").Path(__file__).resolve().parents[2])
    done = subprocess.run([sys.executable, "-W", "error", "-c", code], cwd=root,
                          capture_output=True, text=True, timeout=120)
    assert done.returncode == 0, done.stderr
    assert done.stdout.strip() == "OK"


# ---------------------------------------------------------------------------
# S-03: 구멍이 여럿 남은 한 알
# ---------------------------------------------------------------------------
# 검증자의 절차(t3_holes)로 만든 타원에 정사각 구멍을 뚫은 것 가운데, 수정 전에 둘로 나뉘던 것들.
# (크기, 중심 y, 중심 x, 각도, 구멍 한 변, 구멍의 왼쪽 위 (y, x) 목록)
_HOLED_GRAINS = [
    ("600dpi", 70.61117457559664, 71.47235286999785, 165.91004968217436, 3, [(63, 67), (69, 36), (96, 56)]),
    ("600dpi", 70.93061992390896, 71.18249782784582, 52.311998918958025, 2,
     [(100, 57), (69, 47), (52, 69), (82, 71)]),
    ("600dpi", 71.00511029598992, 71.1657224034978, 142.30135063796854, 3,
     [(53, 97), (87, 75), (82, 60), (86, 45), (61, 82), (60, 67)]),
    ("600dpi", 71.4698327747706, 71.09378217176172, 97.30484796426371, 5,
     [(77, 52), (82, 46), (26, 78), (28, 60), (59, 62), (66, 47), (50, 58), (53, 88), (66, 91), (65, 50)]),
    ("300dpi", 41.55450087865997, 41.78284502529748, 38.34580197818964, 5,
     [(34, 37), (44, 42), (34, 42), (36, 46), (38, 47), (49, 35), (52, 51), (44, 34), (44, 35), (39, 32)]),
    ("300dpi", 41.18577689419268, 41.948611790881635, 17.340187016601153, 3,
     [(42, 33), (49, 45), (39, 44), (49, 39), (42, 28), (42, 27)]),
]
_GRAIN_AXES = {"600dpi": (59.0, 35.5), "300dpi": (29.5, 17.5)}


@pytest.mark.parametrize("case", range(len(_HOLED_GRAINS)))
def test_single_grain_with_several_holes_is_not_split(case):
    size, cy, cx, deg, side, corners = _HOLED_GRAINS[case]
    a, b = _GRAIN_AXES[size]
    s = int(2 * a + 24)
    mask = ellipse((s, s), cy, cx, a, b, deg)
    for y, x in corners:
        mask[y:y + side, x:x + side] = False
    assert _n_components(mask) == 1
    assert ndi.label(~mask)[1] >= 3                            # 구멍이 둘 이상 남아 있습니다
    assert sp._split(mask, check_cuts=False)[1]["n_labels"] >= 2   # 전제: ImageJ 규칙은 나눕니다
    labels, info = sp.split_touching_info(mask)
    assert info["n_labels"] == 1
    assert np.array_equal(labels > 0, mask)


def test_pair_with_pinholes_on_the_neck_is_still_split():
    """두 알이 맞닿은 목 위에 바늘구멍이 둘 있어도(두 조각이 둘러싼 구멍) 둘로 나뉩니다."""
    a, b = 59.0, 35.5
    shape = (int(2 * b + 30), int(4 * a + 30))
    cy = shape[0] / 2 + 0.3
    mid = shape[1] / 2 + 0.2
    overlap = 8
    mask = ellipse(shape, cy, mid - a + overlap / 2, a, b, 0) | ellipse(shape, cy, mid + a - overlap / 2, a, b, 0)
    plain = sp._split(mask, check_cuts=False)[0]
    line_y, line_x = np.nonzero(mask & (plain == 0))
    order = np.argsort(line_y)
    holed = mask.copy()
    for k in (len(order) // 3, 2 * len(order) // 3):           # 목을 지나는 선 위의 두 점을 뚫습니다
        holed[line_y[order[k]], line_x[order[k]]] = False
    assert ndi.label(~holed)[1] == 3
    xx = np.broadcast_to(np.arange(shape[1]), shape)
    labels = sp.split_touching(holed)
    _check_parts_against_regions(labels, holed, [holed & (xx < mid), holed & (xx > mid)])


# ---------------------------------------------------------------------------
# S-09: 영상 테두리에 잘린 맞닿은 쌍
# ---------------------------------------------------------------------------
def border_pair(size, layout, offset):
    """맞닿은 두 낟알의 아래를 영상 테두리가 자릅니다(테두리는 중심에서 offset 픽셀 아래)."""
    a, b = _GRAIN_AXES[size]
    overlap = 2.0 if size == "600dpi" else 1.0
    big = (int(2 * a + 40), int(4 * a + 40))
    cy = a + 20.3
    if layout == "side":                                       # 옆과 옆(세로로 선 두 알)
        cx1 = big[1] / 2 - b + overlap / 2 + 0.2
        cx2 = cx1 + 2 * b - overlap
        mask = ellipse(big, cy, cx1, a, b, 90) | ellipse(big, cy, cx2, a, b, 90)
    else:                                                      # 끝과 끝(가로로 누운 두 알)
        cx1 = a + 10.2
        cx2 = cx1 + 2 * a - overlap
        mask = ellipse(big, cy, cx1, a, b, 0) | ellipse(big, cy, cx2, a, b, 0)
    return np.ascontiguousarray(mask[:int(cy) + offset + 1]), (cx1 + cx2) / 2


@pytest.mark.parametrize("size,layout,offset", [
    ("600dpi", "side", 17), ("600dpi", "end", -4), ("600dpi", "end", 10),
    ("300dpi", "end", -2), ("300dpi", "end", 5),
    ("600dpi", "side", 0), ("300dpi", "side", 8),
])
def test_touching_pair_cut_by_the_image_border_is_split(size, layout, offset):
    mask, mirror_x = border_pair(size, layout, offset)
    assert _n_components(mask) == 1
    xx = np.broadcast_to(np.arange(mask.shape[1]), mask.shape)
    labels = sp.split_touching(mask)
    _check_parts_against_regions(labels, mask, [mask & (xx < mirror_x), mask & (xx > mirror_x)])


def test_depth_without_border_edges_equals_opencv_distance():
    """테두리에 닿지 않는 볼록껍질에서는 깊이 계산이 cv2.pointPolygonTest 와 같습니다(수정 전과 같은 값)."""
    rng = np.random.default_rng(11)
    for _ in range(20):
        pts = rng.integers(5, 60, size=(12, 2)).astype(np.int32)
        hull = cv2.convexHull(pts).reshape(-1, 2).astype(np.float64)
        if len(hull) < 3:
            continue
        edges = (hull, np.roll(hull, -1, axis=0))
        inside = [(float(x), float(y)) for x in range(5, 60, 3) for y in range(5, 60, 3)
                  if cv2.pointPolygonTest(hull.astype(np.float32), (float(x), float(y)), False) >= 0]
        got = sp._depth_inside(edges, np.array(inside))
        want = [cv2.pointPolygonTest(hull.astype(np.float32), p, True) for p in inside]
        assert np.allclose(got, want, atol=1e-4)


# ---------------------------------------------------------------------------
# S-08: 끝이 겹친 채 각을 이룬(V 자) 쌍 - 알려진 동작의 기록
# ---------------------------------------------------------------------------
def v_pair(size, angle, overlap):
    """낟알 1 은 가로로, 낟알 2 는 angle 도 돌려서 두 끝이 overlap 픽셀 겹치게 놓습니다."""
    a, b = _GRAIN_AXES[size]
    s = int(4 * a + 60)
    oy, ox = s / 2 + 0.3, s / 2 + 0.2
    r = a - overlap / 2.0
    t = np.deg2rad(angle)
    f1 = implicit((s, s), oy, ox - r, a, b, 0)
    f2 = implicit((s, s), oy + r * np.sin(t), ox + r * np.cos(t), a, b, angle)
    return f1, f2


# (크기, 각도, 겹침 px, 기대 조각 수). 기대 조각 수는 검증자의 표(t3_vshape, 수정 전과 후 같음)에서 옮겼고,
# ImageJ 규칙 그대로는 이 칸들을 모두 둘로 나눕니다. 1 인 칸은 끊는 선 확인의 대가로 남은 한계입니다.
_V_TABLE = [
    ("600dpi", 0, 2, 2), ("600dpi", 0, 6, 2), ("600dpi", 0, 12, 2),
    ("600dpi", 40, 2, 2), ("600dpi", 40, 6, 2), ("600dpi", 40, 12, 2),
    ("600dpi", 90, 2, 2), ("600dpi", 90, 6, 2), ("600dpi", 90, 12, 1),
    ("300dpi", 0, 1, 2), ("300dpi", 0, 3, 2), ("300dpi", 0, 6, 2),
    ("300dpi", 40, 1, 2), ("300dpi", 40, 3, 2), ("300dpi", 40, 6, 2),
    ("300dpi", 90, 1, 2), ("300dpi", 90, 3, 2), ("300dpi", 90, 6, 1),
]


def test_v_shaped_pairs_known_behaviour():
    observed = []
    for size, angle, overlap, expected in _V_TABLE:
        f1, f2 = v_pair(size, angle, overlap)
        mask = (f1 <= 1) | (f2 <= 1)
        assert _n_components(mask) == 1
        assert _n_components(sp._split(mask, check_cuts=False)[0]) == 2   # ImageJ 규칙은 나눕니다
        labels, info = sp.split_touching_info(mask)
        observed.append((size, angle, overlap, info["n_labels"]))
        if expected == 2:
            # 나뉘는 칸은 두 타원의 음함수 값이 같은 곳(f1 = f2)으로 가른 넓이와 2 % 안입니다.
            _check_parts_against_regions(labels, mask, [mask & (f1 <= f2), mask & (f1 > f2)])
        else:
            assert np.array_equal(labels > 0, mask)            # 안 나뉜 칸은 입력 그대로 한 물체입니다
    assert [row[3] for row in observed] == [row[3] for row in _V_TABLE], observed


# ---------------------------------------------------------------------------
# V3-01·V3-02·V3-03: 셋째 조각까지 넣은 볼록껍질의 부작용
# ---------------------------------------------------------------------------
# 검증자의 생성기(vsplit3 의 kid_var.kid, shapes3.single('kidney'), shapes3.punch_holes)로 만든 것 가운데
# 셋째 조각 규칙을 넣은 뒤 쪼개지던 한 알들입니다. 콩팥 모양 = 타원에서 짧은 축 쪽으로 비켜 놓은 원을
# 뺀 것입니다. (크기, 영상 한 변, 각도, 타원 중심 y, x, 뺀 원의 반지름 비, 뺀 원까지 거리 비,
#              구멍 목록 (왼쪽 위 y, x, 한 변))
# 첫 줄이 검증자가 저장한 kidney_mild_600_3holes.npy 와 같은 픽셀입니다(만들 때 확인).
_HOLED_KIDNEYS = [
    ("600dpi", 142, 152.47956106350756, 71.21036393118014, 71.41156759260505, 0.45, 1.15,
     [(83, 59, 3), (73, 99, 1), (95, 35, 4)]),
    ("600dpi", 142, 64.72697633548036, 71.49318484481346, 71.30604297591245, 0.45, 1.15,
     [(87, 92, 1), (62, 86, 2)]),
    ("600dpi", 142, 131.64593836699723, 71.23025512923729, 71.34815600910473, 0.45, 1.15,
     [(92, 86, 3), (82, 77, 3), (61, 98, 1), (98, 73, 2), (42, 84, 3)]),
    ("300dpi", 83, 103.18857519266716, 41.29674720917942, 41.89618373730754, 0.45, 1.15,
     [(53, 33, 4), (42, 50, 3)]),
    ("300dpi", 83, 13.758352815300059, 41.61078542335322, 41.465666768490316, 0.45, 1.15,
     [(45, 53, 1), (36, 44, 1), (41, 35, 3), (33, 24, 3), (35, 43, 3)]),
    ("600dpi", 138, 152.13639175556955, 69.0, 69.0, 0.55, 1.05, [(84, 84, 4), (56, 91, 2)]),
    ("600dpi", 138, 124.90826070574767, 69.0, 69.0, 0.55, 1.05, [(99, 47, 2), (74, 101, 3), (94, 75, 1)]),
    ("600dpi", 138, 132.94095626919855, 69.0, 69.0, 0.55, 1.05,
     [(36, 82, 1), (87, 66, 3), (64, 90, 1), (96, 50, 2), (41, 97, 2)]),
    ("300dpi", 79, 170.0344873810133, 39.5, 39.5, 0.55, 1.05, [(50, 33, 1), (43, 43, 2)]),
    ("300dpi", 79, 95.10708599611144, 39.5, 39.5, 0.55, 1.05, [(36, 53, 1), (23, 44, 3), (36, 46, 3)]),
    ("300dpi", 79, 4.127992102290719, 39.5, 39.5, 0.55, 1.05,
     [(34, 49, 3), (42, 18, 3), (33, 17, 4), (33, 30, 3), (28, 40, 2)]),
]

_KIDNEY_AXES = {"600dpi": (59.0, 35.5), "300dpi": (29.5, 17.75)}   # 검증자 생성기의 반축(59·35.5 의 1배, 0.5배)

def _largest(mask):
    lab, n = ndi.label(mask, structure=EIGHT)
    if n <= 1:
        return mask
    return lab == (np.argmax(np.bincount(lab.ravel())[1:]) + 1)


def holed_kidney(case):
    """콩팥 모양 한 알에 정사각 구멍을 뚫습니다(검증자의 생성기와 같은 순서)."""
    size, n, deg, cy, cx, rad, dist, holes = _HOLED_KIDNEYS[case]
    a, b = _KIDNEY_AXES[size]
    c = n / 2
    t = np.deg2rad(deg)
    mask = ellipse((n, n), cy, cx, a, b, deg)
    mask &= ~ellipse((n, n), c + np.cos(t) * b * dist, c - np.sin(t) * b * dist, rad * a, rad * a, 0)
    mask = _largest(mask)
    for y, x, side in holes:
        mask[y:y + side, x:x + side] = False
    return _largest(mask)


@pytest.mark.parametrize("case", range(len(_HOLED_KIDNEYS)))
def test_holed_kidney_grain_is_not_split(case):
    """구멍이 둘 이상 남은 콩팥(오목한) 한 알은 나뉘지 않고, 라벨은 입력 그대로 하나입니다(SPEC 5.4)."""
    mask = holed_kidney(case)
    assert _n_components(mask) == 1
    assert ndi.label(~mask)[1] >= 3                            # 구멍이 둘 이상 남아 있습니다
    assert sp._split(mask, check_cuts=False)[1]["n_labels"] >= 3   # 전제: ImageJ 규칙은 셋 이상으로 나눕니다
    labels, info = sp.split_touching_info(mask)
    assert info["n_labels"] == 1
    assert np.array_equal(labels > 0, mask)


def _wave_pair(dpi, overlap, seed):
    """검증자의 t4_realistic.make_pair + add_noise('wave', 1.5) 와 같은 절차로 만든 물결 잡음 쌍.

    두 낟알(음함수 f1, f2)을 무작위 방향에서 맞대고 overlap 픽셀 더 밀어 넣은 뒤, 부호 있는 거리에
    매끈한 잡음(표준편차 1.5 픽셀)을 더해 윤곽을 물결지게 합니다. (마스크, f1, f2)를 돌려줍니다.
    """
    a, b = (59.0, 35.5) if dpi == 600 else (29.5, 17.75)
    rng = np.random.default_rng(seed * 7919 + overlap * 31 + dpi + 15)
    s = int(4 * a + 40)
    c = s / 2
    cy1, cx1 = c + rng.uniform(-0.5, 0.5), c + rng.uniform(-0.5, 0.5)
    d1, d2, phi = rng.uniform(0, 180), rng.uniform(0, 180), rng.uniform(0, 2 * np.pi)
    f1 = implicit((s, s), cy1, cx1, a, b, d1)
    g1 = f1 <= 1.0
    lo, hi = 0.0, 2 * a + 2.0                                  # lo: 겹침, hi: 떨어짐(맞닿는 거리를 이분법으로)
    for _ in range(14):
        mid = (lo + hi) / 2
        g2 = implicit((s, s), cy1 + mid * np.sin(phi), cx1 + mid * np.cos(phi), a, b, d2) <= 1.0
        if (g1 & g2).any():
            lo = mid
        else:
            hi = mid
    d = lo - overlap
    f2 = implicit((s, s), cy1 + d * np.sin(phi), cx1 + d * np.cos(phi), a, b, d2)
    mask = (f1 <= 1) | (f2 <= 1)
    signed = ndi.distance_transform_edt(mask) - ndi.distance_transform_edt(~mask)
    noise = ndi.gaussian_filter(rng.standard_normal(mask.shape), 2.0)
    return _largest(signed + 1.5 * noise / noise.std() > 0), f1, f2


# 셋째 조각 규칙을 넣은 뒤 셋으로 나뉘던 쌍(검증자의 wave_cause 표). 첫 줄이 wave_pair_example.npy 입니다.
# 표의 300 dpi 겹침 10 seed 25 는 규칙을 넣기 전에도 두 조각의 넓이가 정답과 크게 달라(한계) 뺐습니다.
_WAVE_PAIRS = [(600, 1, 82), (600, 3, 10), (600, 6, 41), (600, 6, 52), (600, 10, 16), (600, 10, 91),
               (300, 1, 40), (300, 6, 43), (300, 6, 46)]
WAVE_TOLERANCE = 0.05     # 물결 잡음이 목 둘레 윤곽을 흔들므로 2 % 대신 5 %. 반 갈린 알(오차 약 50 %)은 잡힙니다


@pytest.mark.parametrize("dpi,overlap,seed", _WAVE_PAIRS)
def test_wavy_touching_pair_is_split_into_exactly_two_grains(dpi, overlap, seed):
    """물결 잡음 쌍은 두 조각으로 나뉘고, 조각은 두 낟알의 정답 영역(f1 <= f2 / f1 > f2)과 하나씩 짝지어집니다."""
    mask, f1, f2 = _wave_pair(dpi, overlap, seed)
    assert _n_components(mask) == 1
    assert _n_components(sp._split(mask, check_cuts=False)[0]) >= 3   # 전제: ImageJ 규칙은 셋 이상으로 나눕니다
    labels = sp.split_touching(mask)
    regions = [mask & (f1 <= f2), mask & (f1 > f2)]
    assert labels.max() == 2 and _n_components(labels) == 2, np.bincount(labels.ravel())[1:]
    used = set()
    for region in regions:
        inside = labels[region]
        label = int(np.bincount(inside[inside > 0]).argmax())
        assert label not in used
        used.add(label)
        area, expected = int((labels == label).sum()), int(region.sum())
        assert abs(area - expected) <= WAVE_TOLERANCE * expected, (area, expected)
