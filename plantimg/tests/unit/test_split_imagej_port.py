"""ImageJ 1.54p 소스를 줄 단위로 옮긴 느린 기준 구현과 plantimg.split 을 맞대어 보는 시험입니다.

이 파일의 `ij_*` 함수는 아래 자바 소스를 순수 파이썬 반복문으로 그대로 옮긴 것입니다.
  - ij/plugin/filter/EDM.java           : makeFloatEDM, edmLine, minDist2, toWatershed
  - ij/plugin/filter/MaximumFinder.java : findMaxima(EDM, SEGMENTED), getSortedMaxPoints,
    analyzeAndMarkMaxima, make8bit, trueEdmHeight, cleanupMaxima, watershedSegment,
    processLevel, makeFateTable, watershedPostProcess

plantimg.split 은 같은 규칙을 numpy 로 묶어서 계산하므로 계산 경로가 다릅니다.
두 결과가 픽셀 단위로 같은지 여기서 확인합니다. ImageJ 자체는 이 환경에서 실행하지
못했으므로, 이 이식본이 실제 ImageJ 출력과 같은지는 확인하지 못했습니다.
"""

import numpy as np
import pytest
from scipy import ndimage as ndi

from plantimg import split as sp

# ---------------------------------------------------------------------------
# MaximumFinder 의 상수
# ---------------------------------------------------------------------------
MAXIMUM = 1
LISTED = 2
PROCESSED = 4
MAX_AREA = 8
EQUAL = 16
MAX_POINT = 32
ELIMINATED = 64
DIR_X_OFFSET = (0, 1, 1, 1, 0, -1, -1, -1)
DIR_Y_OFFSET = (-1, -1, 0, 1, 1, 1, 0, -1)
F32 = np.float32
SQRT2 = F32(1.4142135624)
NO_POINT = -1
INT_MAX = 2147483647


# ---------------------------------------------------------------------------
# EDM.java
# ---------------------------------------------------------------------------
def ij_make_float_edm(mask):
    """EDM.makeFloatEDM(ip, 0, false) 를 그대로 옮긴 것입니다(가장자리는 배경이 아님)."""
    mask = np.asarray(mask).astype(bool)
    height, width = mask.shape
    b = mask.ravel().tolist()
    fmax = float(np.finfo(np.float32).max)
    f = [fmax if v else 0.0 for v in b]
    bufs = [[NO_POINT] * width, [NO_POINT] * width]

    def min_dist2(points, p_prev, p_diag, x, y, dist_sqr):
        p0 = points[x]
        nearest = p0
        if p0 != NO_POINT:
            x0 = p0 & 0xFFFF
            y0 = (p0 >> 16) & 0xFFFF
            d1 = (x - x0) * (x - x0) + (y - y0) * (y - y0)
            if d1 < dist_sqr:
                dist_sqr = d1
        if p_diag != p0 and p_diag != NO_POINT:
            x1 = p_diag & 0xFFFF
            y1 = (p_diag >> 16) & 0xFFFF
            d1 = (x - x1) * (x - x1) + (y - y1) * (y - y1)
            if d1 < dist_sqr:
                nearest = p_diag
                dist_sqr = d1
        if p_prev != p_diag and p_prev != NO_POINT:
            x1 = p_prev & 0xFFFF
            y1 = (p_prev >> 16) & 0xFFFF
            d1 = (x - x1) * (x - x1) + (y - y1) * (y - y1)
            if d1 < dist_sqr:
                nearest = p_prev
                dist_sqr = d1
        points[x] = nearest
        return float(F32(dist_sqr))

    def edm_line(offset, y):
        points = bufs[0]
        p_prev = NO_POINT
        p_diag = NO_POINT
        dist_sqr = INT_MAX
        for x in range(width):
            p_next_diag = points[x]
            if not b[offset]:
                points[x] = x | (y << 16)
            else:
                d2 = min_dist2(points, p_prev, p_diag, x, y, dist_sqr)
                if f[offset] > d2:
                    f[offset] = d2
            p_prev = points[x]
            p_diag = p_next_diag
            offset += 1
        offset -= 1
        points = bufs[1]
        p_prev = NO_POINT
        p_diag = NO_POINT
        for x in range(width - 1, -1, -1):
            p_next_diag = points[x]
            if not b[offset]:
                points[x] = x | (y << 16)
            else:
                d2 = min_dist2(points, p_prev, p_diag, x, y, dist_sqr)
                if f[offset] > d2:
                    f[offset] = d2
            p_prev = points[x]
            p_diag = p_next_diag
            offset -= 1

    for y in range(height):
        edm_line(y * width, y)
    for x in range(width):
        bufs[0][x] = NO_POINT
        bufs[1][x] = NO_POINT
    for y in range(height - 1, -1, -1):
        edm_line(y * width, y)
    out = np.array(f, dtype=np.float32).reshape(height, width)
    return np.sqrt(out)  # fp.sqrt(): float 제곱근


# ---------------------------------------------------------------------------
# MaximumFinder.java
# ---------------------------------------------------------------------------
class _MF:
    """MaximumFinder 의 EDM·SEGMENTED 경로(strict=false, excludeOnEdges=false, ROI 없음)."""

    def __init__(self, edm):
        edm = np.asarray(edm, dtype=np.float32)
        self.height, self.width = edm.shape
        w = self.width
        self.pix = edm.ravel()  # float32
        self.dir_offset = (-w, -w + 1, 1, w + 1, w, w - 1, -1, -w - 1)
        self._true_cache = {}

    def is_within(self, x, y, d):
        xmax = self.width - 1
        ymax = self.height - 1
        if d == 0:
            return y > 0
        if d == 1:
            return x < xmax and y > 0
        if d == 2:
            return x < xmax
        if d == 3:
            return x < xmax and y < ymax
        if d == 4:
            return y < ymax
        if d == 5:
            return x > 0 and y < ymax
        if d == 6:
            return x > 0
        if d == 7:
            return x > 0 and y > 0
        return False

    def true_edm_height(self, x, y):
        key = x + y * self.width
        got = self._true_cache.get(key)
        if got is not None:
            return got
        xmax = self.width - 1
        ymax = self.height - 1
        pixels = self.pix
        offset = key
        v = pixels[offset]
        if x == 0 or y == 0 or x == xmax or y == ymax or v == 0:
            res = v
        else:
            true_h = v + F32(0.5) * SQRT2
            ridge_or_max = False
            for d in range(4):
                d2 = (d + 4) % 8
                v1 = pixels[offset + self.dir_offset[d]]
                v2 = pixels[offset + self.dir_offset[d2]]
                if v >= v1 and v >= v2:
                    ridge_or_max = True
                    h = (v1 + v2) / F32(2)
                else:
                    h = min(v1, v2)
                h = h + (F32(1) if d % 2 == 0 else SQRT2)
                if true_h > h:
                    true_h = h
            if not ridge_or_max:
                true_h = v
            res = true_h
        res = F32(res)
        self._true_cache[key] = res
        return res

    # -- getSortedMaxPoints -------------------------------------------------
    def get_sorted_max_points(self, types, global_min, global_max):
        width, height = self.width, self.height
        pix = self.pix
        n_max = 0
        for y in range(height):
            for x in range(width):
                i = x + y * width
                v = pix[i]
                if v == global_min:
                    continue
                v_true = self.true_edm_height(x, y)
                is_max = True
                is_inner = (y != 0 and y != height - 1) and (x != 0 and x != width - 1)
                for d in range(8):
                    if is_inner or self.is_within(x, y, d):
                        x2 = x + DIR_X_OFFSET[d]
                        y2 = y + DIR_Y_OFFSET[d]
                        v_nb = pix[x2 + y2 * width]
                        v_nb_true = self.true_edm_height(x2, y2)
                        if v_nb > v and v_nb_true > v_true:
                            is_max = False
                            break
                if is_max:
                    types[i] = MAXIMUM
                    n_max += 1
        v_factor = F32(2e9 / float(global_max - global_min))
        max_points = []
        for y in range(height):
            for x in range(width):
                p = x + y * width
                if types[p] == MAXIMUM:
                    f_value = self.true_edm_height(x, y)
                    prod = float((f_value - global_min) * v_factor)  # float 곱
                    i_value = INT_MAX if prod >= INT_MAX else int(prod)  # (int) 은 포화됩니다
                    max_points.append((i_value << 32) | p)
        max_points.sort()
        return max_points

    # -- analyzeAndMarkMaxima -----------------------------------------------
    def analyze_and_mark_maxima(self, types, max_points, tolerance, max_sorting_error):
        width, height = self.width, self.height
        pix = self.pix
        tol = F32(tolerance)
        n_max = len(max_points)
        for i_max in range(n_max - 1, -1, -1):
            offset0 = max_points[i_max] & 0xFFFFFFFF
            if types[offset0] & PROCESSED:
                continue
            x0 = offset0 % width
            y0 = offset0 // width
            v0 = self.true_edm_height(x0, y0)
            while True:
                p_list = [offset0]
                types[offset0] |= (EQUAL | LISTED)
                list_i = 0
                sorting_error = False
                max_possible = True
                while list_i < len(p_list):
                    offset = p_list[list_i]
                    x = offset % width
                    y = offset // width
                    is_inner = (y != 0 and y != height - 1) and (x != 0 and x != width - 1)
                    for d in range(8):
                        offset2 = offset + self.dir_offset[d]
                        if (is_inner or self.is_within(x, y, d)) and (types[offset2] & LISTED) == 0:
                            if pix[offset2] <= 0:
                                continue
                            if types[offset2] & PROCESSED:
                                max_possible = False
                                break
                            x2 = x + DIR_X_OFFSET[d]
                            y2 = y + DIR_Y_OFFSET[d]
                            v2 = self.true_edm_height(x2, y2)
                            if v2 > v0 + max_sorting_error:
                                max_possible = False
                                break
                            elif v2 >= v0 - tol:
                                if v2 > v0:
                                    sorting_error = True
                                    offset0 = offset2
                                    v0 = v2
                                    x0 = x2
                                    y0 = y2
                                p_list.append(offset2)
                                types[offset2] |= LISTED
                                if v2 == v0:
                                    types[offset2] |= EQUAL
                    list_i += 1
                if sorting_error:
                    for off in p_list:
                        types[off] = 0
                else:
                    reset_mask = ~(LISTED if max_possible else (LISTED | EQUAL)) & 0xFF
                    for off in p_list:
                        types[off] &= reset_mask
                        types[off] |= PROCESSED
                        if max_possible:
                            types[off] |= MAX_AREA
                    # MAX_POINT 은 SEGMENTED 출력에 쓰이지 않으므로 옮기지 않았습니다.
                if not sorting_error:
                    break
        if n_max == 0:
            for i in range(len(types)):
                types[i] = PROCESSED | MAX_AREA

    # -- make8bit -----------------------------------------------------------
    def make8bit(self, types, global_max):
        threshold = 0.5
        min_value = 1.0
        gmax = float(global_max)
        offset = min_value - (gmax - min_value) * (1.0 / 253 / 2 - 1e-6)
        if gmax - min_value == 0:
            factor = float("inf")
        else:
            factor = 253 / (gmax - min_value)
        if factor > 1:
            factor = 1.0
        pixels = [0] * (self.width * self.height)
        for i in range(self.width * self.height):
            raw = float(self.pix[i])
            if raw < threshold:
                pixels[i] = 0
            elif types[i] & MAX_AREA:
                pixels[i] = 255
            else:
                v = 1 + int(np.floor((raw - offset) * factor + 0.5))  # Math.round
                if v < 1:
                    pixels[i] = 1
                elif v <= 254:
                    pixels[i] = v & 255
                else:
                    pixels[i] = 254
        return pixels

    # -- cleanupMaxima ------------------------------------------------------
    def cleanup_maxima(self, pixels, types, max_points):
        width, height = self.width, self.height
        n_max = len(max_points)
        for i_max in range(n_max - 1, -1, -1):
            offset0 = max_points[i_max] & 0xFFFFFFFF
            if types[offset0] & (MAX_AREA | ELIMINATED):
                continue
            level = pixels[offset0] & 255
            lo_level = level + 1
            p_list = [offset0]
            types[offset0] |= LISTED
            last_len = 1
            saddle_found = False
            while (not saddle_found) and lo_level > 0:
                lo_level -= 1
                last_len = len(p_list)
                list_i = 0
                while True:
                    offset = p_list[list_i]
                    x = offset % width
                    y = offset // width
                    is_inner = (y != 0 and y != height - 1) and (x != 0 and x != width - 1)
                    for d in range(8):
                        offset2 = offset + self.dir_offset[d]
                        if (is_inner or self.is_within(x, y, d)) and (types[offset2] & LISTED) == 0:
                            if (types[offset2] & MAX_AREA) or (
                                (types[offset2] & ELIMINATED) and (pixels[offset2] & 255) >= lo_level
                            ):
                                saddle_found = True
                                break
                            elif (pixels[offset2] & 255) >= lo_level and (types[offset2] & ELIMINATED) == 0:
                                p_list.append(offset2)
                                types[offset2] |= LISTED
                    if saddle_found:
                        break
                    list_i += 1
                    if not (list_i < len(p_list)):
                        break
            for off in p_list:
                types[off] &= ~LISTED & 0xFF
            for list_i in range(last_len):
                off = p_list[list_i]
                pixels[off] = lo_level
                types[off] |= ELIMINATED

    # -- makeFateTable ------------------------------------------------------
    @staticmethod
    def make_fate_table():
        table = [0] * 256
        for item in range(256):
            is_set = [(item & (1 << i)) != 0 for i in range(8)]
            mask = 1
            for i in range(8):
                if is_set[(i + 4) % 8]:
                    table[item] |= mask
                mask *= 2
            for i in range(0, 8, 2):
                if is_set[i]:
                    is_set[(i + 1) % 8] = True
                    is_set[(i + 7) % 8] = True
            transitions = 0
            for i in range(8):
                if is_set[i] != is_set[(i + 1) % 8]:
                    transitions += 1
            if transitions >= 4:
                table[item] = 0
        return table

    # -- processLevel -------------------------------------------------------
    def process_level(self, pas, pixels, fate_table, level_start, level_n_points, coordinates, set_point_list):
        width = self.width
        xmax = width - 1
        ymax = self.height - 1
        n_changed = 0
        n_unchanged = 0
        p = level_start
        for _ in range(level_n_points):
            xy = coordinates[p]
            x, y = xy
            offset = x + y * width
            index = 0
            if y > 0 and pixels[offset - width] == 255:
                index ^= 1
            if x < xmax and y > 0 and pixels[offset - width + 1] == 255:
                index ^= 2
            if x < xmax and pixels[offset + 1] == 255:
                index ^= 4
            if x < xmax and y < ymax and pixels[offset + width + 1] == 255:
                index ^= 8
            if y < ymax and pixels[offset + width] == 255:
                index ^= 16
            if x > 0 and y < ymax and pixels[offset + width - 1] == 255:
                index ^= 32
            if x > 0 and pixels[offset - 1] == 255:
                index ^= 64
            if x > 0 and y > 0 and pixels[offset - width - 1] == 255:
                index ^= 128
            mask = 1 << pas
            if (fate_table[index] & mask) == mask:
                set_point_list[n_changed] = offset
                n_changed += 1
            else:
                coordinates[level_start + n_unchanged] = xy
                n_unchanged += 1
            p += 1
        for i in range(n_changed):
            pixels[set_point_list[i]] = 255
        return n_changed

    # -- watershedSegment ---------------------------------------------------
    def watershed_segment(self, pixels):
        width, height = self.width, self.height
        histogram = [0] * 256
        for v in pixels:
            histogram[v] += 1
        array_size = width * height - histogram[0] - histogram[255]
        coordinates = [None] * array_size
        highest_value = 0
        max_bin_size = 0
        offset = 0
        level_start = [0] * 256
        for v in range(1, 255):
            level_start[v] = offset
            offset += histogram[v]
            if histogram[v] > 0:
                highest_value = v
            if histogram[v] > max_bin_size:
                max_bin_size = histogram[v]
        level_offset = [0] * (highest_value + 1)
        i = 0
        for y in range(height):
            for x in range(width):
                v = pixels[i] & 255
                if 0 < v < 255:
                    offset = level_start[v] + level_offset[v]
                    coordinates[offset] = (x, y)
                    level_offset[v] += 1
                i += 1
        # 자바는 min(maxBinSize, (w*h+2)/3) 크기로 잡지만, 여기서는 넘침만 없도록 넉넉히 잡습니다.
        set_point_list = [0] * max(1, array_size)
        table = self.make_fate_table()
        direction_sequence = (7, 3, 1, 5, 0, 4, 2, 6)
        for level in range(highest_value, 0, -1):
            remaining = histogram[level]
            idle = 0
            while remaining > 0 and idle < 8:
                d_index = 0
                while True:
                    n = self.process_level(
                        direction_sequence[d_index % 8], pixels, table,
                        level_start[level], remaining, coordinates, set_point_list,
                    )
                    remaining -= n
                    if n > 0:
                        idle = 0
                    d_index += 1
                    # } while (remaining>0 && idle++<8);
                    if not (remaining > 0):
                        break
                    cond = idle < 8
                    idle += 1
                    if not cond:
                        break
            if remaining > 0 and level > 1:
                next_level = level
                while True:
                    next_level -= 1
                    if not (next_level > 1 and histogram[next_level] == 0):
                        break
                if next_level > 0:
                    new_next_level_end = level_start[next_level] + histogram[next_level]
                    p = level_start[level]
                    for _ in range(remaining):
                        xy = coordinates[p]
                        x, y = xy
                        p_offset = x + y * width
                        add_to_next = False
                        if x == 0 or y == 0 or x == width - 1 or y == height - 1:
                            add_to_next = True
                        else:
                            for d in range(8):
                                if self.is_within(x, y, d) and pixels[p_offset + self.dir_offset[d]] == 0:
                                    add_to_next = True
                                    break
                        if add_to_next:
                            coordinates[new_next_level_end] = xy
                            new_next_level_end += 1
                        p += 1
                    histogram[next_level] = new_next_level_end - level_start[next_level]

    # -- findMaxima ---------------------------------------------------------
    def find_maxima_segmented(self, tolerance=0.5):
        n = self.width * self.height
        types = [0] * n
        global_min = F32(self.pix.min())
        global_max = F32(self.pix.max())
        maximum_possible = bool(global_max > global_min)
        if maximum_possible:
            max_points = self.get_sorted_max_points(types, global_min, global_max)
        else:
            max_points = []
        max_sorting_error = F32(1.1) * (SQRT2 / F32(2))
        self.analyze_and_mark_maxima(types, max_points, tolerance, max_sorting_error)
        pixels = self.make8bit(types, global_max)
        self.types_after_analysis = list(types)
        self.pixels_before_cleanup = list(pixels)
        self.cleanup_maxima(pixels, types, max_points)
        self.pixels_after_cleanup = list(pixels)
        self.watershed_segment(pixels)
        # watershedPostProcess
        out = [255 if p == 255 else 0 for p in pixels]
        return np.array(out, dtype=np.uint8).reshape(self.height, self.width)


def ij_watershed_from_edm(mask, edm):
    """EDM.toWatershed 에서 거리 지도만 바깥에서 받은 것입니다. 반환: bool 영상."""
    mask = np.asarray(mask).astype(bool)
    mf = _MF(edm)
    seg = mf.find_maxima_segmented(0.5)
    return (seg == 255) & mask, mf  # ip.copyBits(maxIp, AND)


def ij_watershed(mask):
    """EDM.toWatershed 전체(ImageJ 의 근사 거리 지도 포함)를 옮긴 것입니다. 반환: bool 영상."""
    mask = np.asarray(mask).astype(bool)
    return ij_watershed_from_edm(mask, ij_make_float_edm(mask))[0]


def exact_edm(mask):
    """무식한 방법에 가까운 독립 계산: scipy 의 정확한 유클리드 거리 변환(float32)."""
    mask = np.asarray(mask).astype(bool)
    if mask.all():
        return np.full(mask.shape, np.sqrt(np.float32(np.finfo(np.float32).max)), dtype=np.float32)
    return ndi.distance_transform_edt(mask).astype(np.float32)


# ---------------------------------------------------------------------------
# 시험용 모양
# ---------------------------------------------------------------------------
def _ellipse(shape, cy, cx, a, b, deg):
    yy, xx = np.mgrid[0:shape[0], 0:shape[1]]
    t = np.deg2rad(deg)
    u = (xx - cx) * np.cos(t) + (yy - cy) * np.sin(t)
    v = -(xx - cx) * np.sin(t) + (yy - cy) * np.cos(t)
    return (u / a) ** 2 + (v / b) ** 2 <= 1.0


def _random_blobs(rng, shape, n):
    m = np.zeros(shape, bool)
    for _ in range(n):
        cy = rng.uniform(0, shape[0])
        cx = rng.uniform(0, shape[1])
        a = rng.uniform(3, 14)
        b = rng.uniform(2, 9)
        m |= _ellipse(shape, cy, cx, a, b, rng.uniform(0, 180))
    return m


def _same_partition(labels, seg_bool):
    """labels>0 이 seg_bool 과 같고, 라벨이 seg_bool 의 8-연결 성분과 일대일인지 봅니다."""
    if not np.array_equal(labels > 0, seg_bool):
        return False
    ref, n = ndi.label(seg_bool, structure=np.ones((3, 3), int))
    if n != labels.max():
        return False
    pairs = np.unique(np.stack([labels[seg_bool], ref[seg_bool]], axis=1), axis=0)
    return len(pairs) == n


CASES = []
_rng = np.random.default_rng(20261207)
for _k in range(14):
    CASES.append(("blobs%d" % _k, _random_blobs(_rng, (44, 60), int(_rng.integers(2, 7)))))
for _k in range(4):
    _m = _random_blobs(_rng, (40, 52), 4)
    _m ^= (_rng.random(_m.shape) < 0.04) & ndi.binary_dilation(_m)  # 가장자리·속 잡음
    CASES.append(("noisy%d" % _k, _m))
CASES.append(("pair_h", _ellipse((40, 90), 20, 24, 22, 10, 0) | _ellipse((40, 90), 20, 66, 22, 10, 0)))
CASES.append(("pair_v", _ellipse((70, 60), 20, 30, 24, 11, 0) | _ellipse((70, 60), 41, 30, 24, 11, 0)))
CASES.append(("pair_diag", _ellipse((70, 70), 22, 22, 20, 9, 45) | _ellipse((70, 70), 47, 47, 20, 9, 45)))
CASES.append(("three", _ellipse((34, 110), 17, 20, 18, 9, 0) | _ellipse((34, 110), 17, 55, 18, 9, 0)
              | _ellipse((34, 110), 17, 90, 18, 9, 0)))
_rect = np.zeros((40, 80), bool)
_rect[8:30, 6:74] = True
CASES.append(("rect", _rect))
_ring = _ellipse((60, 64), 30, 32, 28, 25, 0) & ~_ellipse((60, 64), 31, 33, 17, 14, 0)
CASES.append(("ring", _ring))
_edge = _ellipse((30, 60), 0, 14, 16, 9, 20) | _ellipse((30, 60), 14, 59, 14, 8, 80) | _ellipse((30, 60), 29, 30, 15, 6, 0)
CASES.append(("touch_border", _edge))
CASES.append(("full", np.ones((9, 11), bool)))
CASES.append(("empty", np.zeros((9, 11), bool)))
_thin = np.zeros((20, 30), bool)
_thin[3, 2:25] = True
_thin[5:8, 4:7] = True
_thin[5:8, 9:12] = True
_thin[6, 7:9] = True
_thin[12:17, 3:8] = True
_thin[14, 8:12] = True
_thin[12:17, 12:17] = True
CASES.append(("thin_bridges", _thin))
# 영상 왼쪽 가장자리에 닿은 덩어리. watershedSegment 에서 '어느 방향으로도 채우지 못하고 남은 픽셀을
# 다음 단계로 넘기는' 규칙이 결과를 바꾸는 드문 경우입니다(난수 마스크 3294개 가운데 1개꼴로 찾음).
_BORDER_CARRY = (
    "...........##############",
    "...........#############.",
    "..........#.#####.#######",
    "..........###############",
    ".........########.####.##",
    "........#################",
    ".......#####.########..##",
    "......#########.##.######",
    ".....####################",
    "....##############.######",
    "...#.#################.##",
    "..#######################",
    ".#######.#####.##########",
    ".#####################..#",
    "####.####################",
    "#########.###############",
    "####.#############.######",
    "#.###########.###########",
    "#########################",
    "############.##########..",
    "#####################....",
    "##########.########..#...",
    "#############.###.#......",
    "###########.##.##........",
    "####.##########..........",
    ".#############...........",
    "###########..............",
    "########.................",
    "#####....................",
    ".........................",
)
CASES.append(("border_carry", np.array([[c == "#" for c in row] for row in _BORDER_CARRY])))


@pytest.mark.parametrize("name,mask", CASES, ids=[c[0] for c in CASES])
def test_raw_equals_literal_port(name, mask):
    """ImageJ 규칙 그대로의 결과(선 되돌리기 전)가 줄 단위 이식본과 픽셀 단위로 같아야 합니다."""
    ref, _ = ij_watershed_from_edm(mask, exact_edm(mask))
    got = sp._imagej_segmented(mask)
    assert got.dtype == bool
    assert np.array_equal(got, ref), "픽셀 %d개가 다릅니다." % int((got != ref).sum())


@pytest.mark.parametrize("name,mask", CASES, ids=[c[0] for c in CASES])
def test_labels_versus_literal_port(name, mask):
    """끊는 선 확인을 끈 라벨은 이식본 결과에 '한 라벨에만 닿는 선 픽셀 되돌리기'만 더한 것이어야 합니다."""
    ref, _ = ij_watershed_from_edm(mask, exact_edm(mask))
    labels, info = sp._split(mask, check_cuts=False)
    assert labels.dtype == np.int32
    fg = labels > 0
    # 되돌리기는 픽셀을 더할 뿐이며, 원래 마스크 밖으로 나가지 않습니다.
    assert not (ref & ~fg).any()
    assert not (fg & ~mask).any()
    # 이식본의 8-연결 조각 수와 라벨 수가 같아야 합니다(되돌리기가 조각을 잇지 않음).
    _, n_ref = ndi.label(ref, structure=np.ones((3, 3), int))
    assert labels.max() == n_ref == info["n_labels"]
    lab2, n2 = ndi.label(fg, structure=np.ones((3, 3), int))
    assert n2 == n_ref
    # 남은 배경(선) 픽셀 가운데 '라벨 하나에만 닿은 것'은 없어야 합니다. 두 라벨 이상에 닿은 것이
    # 경계선이고, 어느 라벨에도 닿지 않은 것은 선 픽셀을 거쳐야만 닿는 돌기입니다(ImageJ 도 지웁니다).
    line = mask & ~fg
    pad = np.pad(labels, 1)
    ys, xs = np.nonzero(line)
    for y, x in zip(ys.tolist(), xs.tolist()):
        nb = pad[y:y + 3, x:x + 3].ravel()
        assert len(set(nb[nb > 0].tolist())) != 1, (name, y, x)


def test_true_height_matches_literal_port():
    """봉우리 높이 보정(trueEdmHeight)이 float32 비트까지 같아야 합니다."""
    rng = np.random.default_rng(5)
    for _ in range(6):
        mask = _random_blobs(rng, (36, 44), 5)
        edm = exact_edm(mask)
        mf = _MF(edm)
        ref = np.array(
            [[mf.true_edm_height(x, y) for x in range(mask.shape[1])] for y in range(mask.shape[0])],
            dtype=np.float32,
        )
        got = sp._true_edm_height(edm)
        assert got.dtype == np.float32
        assert np.array_equal(got, ref)


def test_max_area_matches_literal_port():
    """허용차 0.5 안의 봉우리 영역(MAX_AREA)이 analyzeAndMarkMaxima 이식본과 같아야 합니다."""
    rng = np.random.default_rng(11)
    for _ in range(8):
        mask = _random_blobs(rng, (40, 50), 5)
        edm = exact_edm(mask)
        _, mf = ij_watershed_from_edm(mask, edm)
        ref = (np.array(mf.types_after_analysis).reshape(mask.shape) & MAX_AREA) != 0
        got = sp._max_area(edm, sp._true_edm_height(edm))
        assert np.array_equal(got, ref)


def test_cleanup_matches_literal_port():
    """표식 없는 봉우리 깎기(cleanupMaxima)가 이식본과 같은 8비트 값을 내야 합니다."""
    rng = np.random.default_rng(12)
    for _ in range(8):
        mask = _random_blobs(rng, (40, 50), 6)
        edm = exact_edm(mask)
        _, mf = ij_watershed_from_edm(mask, edm)
        ref8 = np.array(mf.pixels_before_cleanup, dtype=np.uint8).reshape(mask.shape)
        refc = np.array(mf.pixels_after_cleanup, dtype=np.uint8).reshape(mask.shape)
        max_area = sp._max_area(edm, sp._true_edm_height(edm))
        got8 = sp._make8bit(edm, max_area, float(edm.max()))
        assert np.array_equal(got8, ref8)
        assert np.array_equal(sp._cleanup_maxima(got8), refc)


def test_fate_table_matches_literal_port():
    assert sp._FATE_TABLE.tolist() == _MF.make_fate_table()


def test_full_imagej_port_with_approximate_edm_small_shapes():
    """ImageJ 의 근사 거리 지도까지 옮긴 전체 이식본과도 작은 모양에서는 같아야 합니다.

    ImageJ 의 거리 지도는 거리 13 미만에서 정확하다고 소스 주석에 적혀 있습니다.
    여기 모양은 모두 그보다 가늘어서 두 거리 지도가 같아야 합니다.
    """
    for name, mask in CASES:
        if mask.all() or not mask.any():
            continue
        e_ij = ij_make_float_edm(mask)
        e_ex = exact_edm(mask)
        if e_ex.max() >= 13:
            continue
        assert np.array_equal(e_ij, e_ex), name
        assert np.array_equal(sp._imagej_segmented(mask), ij_watershed(mask)), name


def _stamp(shape, items):
    m = np.zeros(shape, bool)
    for cy, cx, a, b, deg in items:
        m |= _ellipse(shape, cy, cx, a, b, deg)
    return m


GRAIN_CASES = {
    "end_to_end": _stamp((100, 380), [(50.3, 100.2, 90, 38, 0), (50.3, 274.2, 90, 38, 0)]),
    "side_by_side": _stamp((170, 200), [(46.3, 100.2, 90, 38, 0), (118.3, 100.2, 90, 38, 0)]),
    "oblique": _stamp((190, 230), [(60.3, 70.2, 60, 25, 35), (128.0, 160.0, 60, 25, 35)]),
    "different_sizes": _stamp((100, 330), [(50.3, 100.2, 90, 38, 0), (50.3, 244.2, 60, 25, 0)]),
    "three_in_a_row": _stamp((70, 380), [(35.2, 70.3, 60, 25, 0), (35.2, 186.3, 60, 25, 0), (35.2, 302.3, 60, 25, 0)]),
}


@pytest.mark.parametrize("name", sorted(GRAIN_CASES))
def test_touching_grains_versus_full_imagej_port(name):
    """낟알 크기(거리 13 이상, ImageJ 의 거리 지도가 근사인 범위)에서 전체 이식본과 넓이 2 % 안.

    전체 이식본은 ImageJ 의 근사 거리 지도(makeFloatEDM)부터 Watershed 끝까지를 옮긴 것입니다.
    SPEC 8장의 기준(ImageJ Watershed 대비 넓이 2 %)을 ImageJ 대신 이 이식본에 대어 봅니다.
    """
    mask = GRAIN_CASES[name]
    assert exact_edm(mask).max() >= 13
    ref = ij_watershed(mask)
    ref_lab, n_ref = ndi.label(ref, structure=np.ones((3, 3), int))
    labels, info = sp.split_touching_info(mask)
    assert info["n_labels"] == n_ref == (3 if name == "three_in_a_row" else 2)
    for k in range(1, n_ref + 1):
        piece = ref_lab == k
        ours = np.bincount(labels[piece]).argmax()                 # 그 조각과 겹치는 우리 라벨
        assert ours > 0
        area_ref, area = int(piece.sum()), int((labels == ours).sum())
        assert abs(area - area_ref) / area_ref <= 0.02, (name, area, area_ref)
