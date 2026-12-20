"""사진 보기용 자료: 타일 피라미드, 타일 JPEG, 윤곽 2진 꼴, 번호 자리(docs/PHASE4_PLAN.md 3장).

계측은 언제나 원본 해상도에서 합니다. 이 모듈이 만드는 줄인 그림과 타일은 화면에 보이기만 하고 계측에 쓰지 않습니다.
파일을 쓰지 않습니다(타일은 메모리에서 JPEG 로 만듦).

좌표 약속(엔진 윤곽과 같음): 원본 픽셀 (열 c, 행 r) 은 [c, c+1) × [r, r+1) 입니다. 윤곽 꼭짓점은 픽셀 모서리의 정수
좌표이고, 번호 자리는 픽셀 중심(c + 0.5, r + 0.5)입니다.

타일 피라미드
- 단계 0 은 원본입니다. 단계 L 은 단계 L−1 을 cv2.resize(…, (ceil(w/2), ceil(h/2)), interpolation=cv2.INTER_AREA)
  로 줄인 것입니다(홀수 크기는 올림). 가장 작은 단계의 가로·세로가 모두 타일 크기(512) 이하가 되면 멈춥니다.
- 단계 L 의 타일 (tx, ty) 는 그 단계 배열의 [ty·512, (ty+1)·512) 행 × [tx·512, (tx+1)·512) 열입니다. 오른쪽·아래
  가장자리 타일은 남은 만큼만 있어 512 보다 작습니다(채우지 않음).
- 단계 L 의 픽셀 x 는 원본의 [x·sx, (x+1)·sx) 입니다. sx = 원본 가로 ÷ 단계 L 가로(pyramid_info 의 'scale_x').
  크기가 모두 짝수이면 sx = 2^L 이고, 홀수를 올림한 단계가 있으면 2^L 보다 조금 작습니다
  (예: 14000×9900 의 단계 5 는 438×310, sx = 14000/438 = 31.96). INTER_AREA 의 넓이 평균이 이 비율로 하므로,
  화면은 2^L 대신 scale_x·scale_y 로 놓으면 원본 좌표와 어긋나지 않습니다.
"""

import math
import struct

import cv2
import numpy as np
from scipy import ndimage

__all__ = [
    "TILE_SIZE",
    "JPEG_QUALITY",
    "OUTLINE_MAGIC",
    "TileRangeError",
    "pyramid_shapes",
    "build_pyramid",
    "pyramid_info",
    "tile_grid",
    "get_tile",
    "encode_jpeg",
    "tile_jpeg",
    "encode_outlines",
    "decode_outlines",
    "object_geometry",
    "label_anchor",
    "OVERLAY_MAX",
    "overlay_level",
    "overlay_sample_index",
    "category_overlay",
    "encode_png_rgba",
]

TILE_SIZE = 512
JPEG_QUALITY = 85
OUTLINE_MAGIC = b"PLO1"

_I16_ESCAPE = -32768              # 윤곽 2진 꼴에서 'i32 로 적은 걸음이 뒤따름' 표시
_I16_MAX = 32767
_MAX_DIRECT_LABEL = 1_000_000     # 이보다 큰 번호가 있으면 번호를 줄여서 찾습니다(plantimg.measure 와 같음)


class TileRangeError(ValueError):
    """없는 단계나 타일 번호를 달라고 했을 때(서버는 404 로 답하면 됩니다)."""


# ---------------------------------------------------------------------------
# 타일 피라미드
# ---------------------------------------------------------------------------

def pyramid_shapes(height, width, tile_size=TILE_SIZE):
    """단계별 (세로, 가로) 목록. [0] 은 원본 크기입니다.

    다음 단계는 (ceil(h/2), ceil(w/2)) 이고, 가로·세로가 모두 tile_size 이하인 단계에서 멈춥니다.
    예: (14000, 9900) → (7000, 4950), (3500, 2475), (1750, 1238), (875, 619), (438, 310). 여섯 단계입니다.
    """
    h, w = int(height), int(width)
    if h < 1 or w < 1:
        raise ValueError("사진 크기는 1 이상이어야 합니다. 받은 크기: %d×%d" % (w, h))
    if int(tile_size) < 1:
        raise ValueError("타일 크기는 1 이상이어야 합니다. 받은 값: %r" % (tile_size,))
    shapes = [(h, w)]
    while max(h, w) > tile_size:
        h, w = (h + 1) // 2, (w + 1) // 2
        shapes.append((h, w))
    return shapes


def build_pyramid(image, tile_size=TILE_SIZE):
    """사진(원본)의 타일 피라미드: 단계별 배열 목록. [0] 은 넘긴 배열 그 자체입니다(복사하지 않음).

    매개변수: image 는 (H, W, 3) 이나 (H, W) uint8 배열(plantimg.api.read_image 가 준 RGB). 바꾸지 않습니다.
    돌려주는 값: list[np.ndarray]. 단계 L 은 단계 L−1 을 INTER_AREA 로 반씩 줄인 것(이 모듈 첫머리).
    추가 메모리는 원본의 약 1/3 입니다.
    예외: ValueError(모양·자료형이 맞지 않을 때).
    """
    arr = np.asarray(image)
    if arr.dtype != np.uint8 or not (arr.ndim == 2 or (arr.ndim == 3 and arr.shape[2] == 3)):
        raise ValueError("사진은 (H, W, 3) 이나 (H, W) uint8 배열이어야 합니다. 받은 모양: %s, 자료형: %s"
                         % (arr.shape, arr.dtype))
    shapes = pyramid_shapes(arr.shape[0], arr.shape[1], tile_size)
    levels = [arr]
    for h, w in shapes[1:]:
        levels.append(cv2.resize(levels[-1], (w, h), interpolation=cv2.INTER_AREA))
    return levels


def tile_grid(shape, tile_size=TILE_SIZE):
    """(세로, 가로) 크기의 단계를 덮는 타일 수 (가로 개수, 세로 개수)."""
    h, w = int(shape[0]), int(shape[1])
    return (w + tile_size - 1) // tile_size, (h + tile_size - 1) // tile_size


def pyramid_info(levels, tile_size=TILE_SIZE):
    """화면에 보낼 단계 정보 목록(JSON 으로 쓸 수 있는 값).

    원소: {'level': L, 'width': 가로, 'height': 세로, 'cols': 가로 타일 수, 'rows': 세로 타일 수,
           'scale_x': 원본 가로 ÷ 이 단계 가로, 'scale_y': 원본 세로 ÷ 이 단계 세로, 'tile_size': 타일 크기}
    levels 는 build_pyramid 의 결과이거나 pyramid_shapes 의 (세로, 가로) 목록입니다.
    """
    shapes = [tuple(lv.shape[:2]) if hasattr(lv, "shape") else (int(lv[0]), int(lv[1])) for lv in levels]
    h0, w0 = shapes[0]
    out = []
    for level, (h, w) in enumerate(shapes):
        cols, rows = tile_grid((h, w), tile_size)
        out.append({"level": level, "width": int(w), "height": int(h), "cols": cols, "rows": rows,
                    "scale_x": w0 / w, "scale_y": h0 / h, "tile_size": int(tile_size)})
    return out


def get_tile(levels, level, tx, ty, tile_size=TILE_SIZE):
    """단계 level 의 타일 (tx, ty) 배열(그 단계 배열의 일부를 보는 뷰. 복사하지 않음).

    예외: TileRangeError(없는 단계나 범위 밖 타일 번호).
    """
    try:
        level, tx, ty = int(level), int(tx), int(ty)
    except (TypeError, ValueError):
        raise TileRangeError("타일 번호는 정수여야 합니다. 받은 값: %r, %r, %r" % (level, tx, ty))
    if not 0 <= level < len(levels):
        raise TileRangeError("단계 %d 이 없습니다. 단계는 0~%d 입니다." % (level, len(levels) - 1))
    arr = levels[level]
    cols, rows = tile_grid(arr.shape, tile_size)
    if not (0 <= tx < cols and 0 <= ty < rows):
        raise TileRangeError("단계 %d 에 타일 (%d, %d) 이 없습니다. 가로 0~%d, 세로 0~%d 입니다."
                             % (level, tx, ty, cols - 1, rows - 1))
    return arr[ty * tile_size:(ty + 1) * tile_size, tx * tile_size:(tx + 1) * tile_size]


def encode_jpeg(image, quality=JPEG_QUALITY):
    """RGB(또는 회색) uint8 배열 → JPEG 바이트(메모리에서. 파일을 쓰지 않음).

    cv2.imencode 는 BGR 순서를 받으므로 RGB 를 BGR 로 바꿔 넘깁니다. 품질 기본 85, 색 표본은 OpenCV 기본(4:2:0)입니다.
    예외: ValueError(모양·자료형이 맞지 않거나 품질이 1~100 밖이거나 인코딩에 실패).
    """
    arr = np.asarray(image)
    q = int(quality)
    if not 1 <= q <= 100:
        raise ValueError("JPEG 품질은 1~100 이어야 합니다. 받은 값: %r" % (quality,))
    if arr.dtype != np.uint8 or arr.size == 0 or not (arr.ndim == 2 or (arr.ndim == 3 and arr.shape[2] == 3)):
        raise ValueError("타일은 비지 않은 (h, w, 3) 이나 (h, w) uint8 배열이어야 합니다. 받은 모양: %s, 자료형: %s"
                         % (arr.shape, arr.dtype))
    src = cv2.cvtColor(arr, cv2.COLOR_RGB2BGR) if arr.ndim == 3 else arr
    ok, buf = cv2.imencode(".jpg", src, [int(cv2.IMWRITE_JPEG_QUALITY), q])
    if not ok:
        raise ValueError("타일을 JPEG 로 만들지 못했습니다. 사진을 다시 열어 주십시오.")
    return buf.tobytes()


def tile_jpeg(levels, level, tx, ty, quality=JPEG_QUALITY, tile_size=TILE_SIZE):
    """get_tile + encode_jpeg. 예외: TileRangeError, ValueError."""
    return encode_jpeg(get_tile(levels, level, tx, ty, tile_size), quality)


# ---------------------------------------------------------------------------
# 윤곽 2진 꼴
# ---------------------------------------------------------------------------

def encode_outlines(polygons):
    """물체 윤곽(plantimg.measure.outline_polygons 의 결과) → 2진 바이트.

    꼴(모두 little-endian, 덧붙임 없음, 모든 묶음이 4바이트 경계에서 시작)
        머리   : magic 4바이트 b'PLO1' | count u32(물체 수)
        물체마다(번호가 작은 것부터):
                 label u32 | n u32(꼭짓점 수, 1 이상) | x0 i32 | y0 i32(첫 꼭짓점)
                 그 뒤 꼭짓점 1 … n−1 을 차례로 하나씩 적습니다. 꼭짓점 k 는 둘 가운데 한 꼴입니다.
                   보통 걸음 : dx i16 | dy i16                    (4바이트) 꼭짓점 k = 꼭짓점 k−1 + (dx, dy).
                                dx·dy 가 모두 −32767~32767 일 때만 씁니다.
                   넓은 걸음 : −32768 i16 | 0 i16 | x i32 | y i32  (12바이트) 꼭짓점 k = (x, y)(절대 좌표).
                                차이가 위 범위를 넘을 때 씁니다.
                 보통 걸음의 dx 는 −32768 이 될 수 없으므로 첫 i16 이 −32768 이면 넓은 걸음입니다.
        닫힌 다각형입니다. 마지막 꼭짓점 다음은 첫 꼭짓점이고, 첫 꼭짓점을 끝에 다시 적지 않습니다.
        좌표는 원본 영상의 픽셀 모서리 정수 좌표입니다(이 모듈 첫머리의 좌표 약속).
    화면(JS)에서 푸는 법: DataView 로 off=8 부터 물체마다 getUint32(off, true)·getUint32(off+4, true)·
        getInt32(off+8, true)·getInt32(off+12, true) 를 읽고 off += 16. 꼭짓점마다 a = getInt16(off, true) 이
        −32768 이면 x = getInt32(off+4, true), y = getInt32(off+8, true), off += 12, 아니면
        x += a, y += getInt16(off+2, true), off += 4. 다 읽으면 off 는 전체 길이와 같습니다.

    매개변수: polygons = {번호(int): (xs, ys)}. xs, ys 는 길이가 같은 정수 1차원 배열입니다.
    돌려주는 값: bytes. 물체가 없으면 8바이트(머리만)입니다.
    예외: ValueError(번호가 0~4294967295 밖, 꼭짓점이 없거나 길이가 다름, 좌표가 i32 밖).
    """
    labels = sorted(int(k) for k in polygons)
    parts = [OUTLINE_MAGIC, struct.pack("<I", len(labels))]
    for label in labels:
        xs, ys = polygons[label]
        xs = np.asarray(xs).astype(np.int64).ravel()
        ys = np.asarray(ys).astype(np.int64).ravel()
        n = xs.size
        if not 0 <= label <= 0xFFFFFFFF:
            raise ValueError("물체 번호 %d 는 0~4294967295 안이어야 합니다." % label)
        if n < 1 or ys.size != n:
            raise ValueError("물체 %d 의 꼭짓점 xs·ys 는 길이가 같고 하나 이상이어야 합니다. 받은 길이: %d, %d"
                             % (label, n, ys.size))
        lo, hi = min(xs.min(), ys.min()), max(xs.max(), ys.max())
        if lo < -(2 ** 31) or hi > 2 ** 31 - 1:
            raise ValueError("물체 %d 의 좌표가 i32 범위를 넘습니다." % label)
        parts.append(struct.pack("<IIii", label, n, int(xs[0]), int(ys[0])))
        if n == 1:
            continue
        dx = np.diff(xs)
        dy = np.diff(ys)
        wide = (np.abs(dx) > _I16_MAX) | (np.abs(dy) > _I16_MAX)
        if not wide.any():
            steps = np.empty(2 * (n - 1), dtype="<i2")
            steps[0::2] = dx
            steps[1::2] = dy
            parts.append(steps.tobytes())
            continue
        for k, (a, b, w) in enumerate(zip(dx.tolist(), dy.tolist(), wide.tolist()), start=1):
            if w:
                parts.append(struct.pack("<hhii", _I16_ESCAPE, 0, int(xs[k]), int(ys[k])))
            else:
                parts.append(struct.pack("<hh", a, b))
    return b"".join(parts)


def decode_outlines(data):
    """encode_outlines 의 바이트 → {번호(int): (xs, ys)}(int32 1차원 배열). 시험과 점검용입니다.

    예외: ValueError(magic 이 다름, 길이가 모자람, 끝에 남는 바이트, 꼭짓점 수 0, 좌표가 i32 밖).
    """
    buf = bytes(data)
    if len(buf) < 8 or buf[:4] != OUTLINE_MAGIC:
        raise ValueError("윤곽 자료의 머리가 'PLO1' 이 아닙니다.")
    (count,) = struct.unpack_from("<I", buf, 4)
    off = 8
    out = {}
    for _ in range(count):
        if off + 16 > len(buf):
            raise ValueError("윤곽 자료가 중간에 끊겼습니다(물체 머리).")
        label, n, x0, y0 = struct.unpack_from("<IIii", buf, off)
        off += 16
        if n < 1:
            raise ValueError("물체 %d 의 꼭짓점 수가 0 입니다." % label)
        xs = np.empty(n, dtype=np.int64)
        ys = np.empty(n, dtype=np.int64)
        xs[0], ys[0] = x0, y0
        i = 1
        while i < n:
            k = min(n - i, (len(buf) - off) // 4)
            if k < 1:
                raise ValueError("윤곽 자료가 중간에 끊겼습니다(물체 %d 의 걸음)." % label)
            pairs = np.frombuffer(buf, dtype="<i2", count=2 * k, offset=off).reshape(k, 2)
            esc = np.flatnonzero(pairs[:, 0] == _I16_ESCAPE)
            m = int(esc[0]) if esc.size else k
            if m:
                xs[i:i + m] = xs[i - 1] + np.cumsum(pairs[:m, 0], dtype=np.int64)
                ys[i:i + m] = ys[i - 1] + np.cumsum(pairs[:m, 1], dtype=np.int64)
            i += m
            off += 4 * m
            if esc.size:
                if off + 12 > len(buf):
                    raise ValueError("윤곽 자료가 중간에 끊겼습니다(물체 %d 의 넓은 걸음)." % label)
                _, _, a, b = struct.unpack_from("<hhii", buf, off)
                xs[i], ys[i] = a, b
                i += 1
                off += 12
        if min(xs.min(), ys.min()) < -(2 ** 31) or max(xs.max(), ys.max()) > 2 ** 31 - 1:
            raise ValueError("물체 %d 의 좌표가 i32 범위를 넘습니다." % label)
        out[int(label)] = (xs.astype(np.int32), ys.astype(np.int32))
    if off != len(buf):
        raise ValueError("윤곽 자료 끝에 남는 바이트가 %d 개 있습니다." % (len(buf) - off))
    return out


# ---------------------------------------------------------------------------
# 번호 자리, 경계 상자, 넓이
# ---------------------------------------------------------------------------

def label_anchor(mask):
    """물체 마스크(2차원 bool)에서 경계에서 가장 먼 물체 픽셀 (열, 행)(배열 안 정수 좌표).

    경계까지의 거리 = 그 픽셀 중심에서 가장 가까운 '물체가 아닌 픽셀'(구멍, 다른 물체, 배경, 배열 밖) 중심까지의
    유클리드 거리입니다. 가장 먼 픽셀이 여럿이면 래스터 순서(위 줄부터, 줄 안에서는 왼쪽부터)로 첫 것입니다.
    빠르게 하려고 cv2.distanceTransform(DIST_L2, PRECISE, float32)으로 후보(최댓값 근처)를 고르고, 후보 둘레 창에서
    scipy.ndimage.distance_transform_edt(float64, 정확)로 다시 재어 고릅니다. 정확한 값으로 순서를 정하므로 float32
    반올림 때문에 동점이 갈리지 않습니다.
    예외: ValueError(2차원이 아니거나 물체 픽셀이 없음).
    """
    obj = np.asarray(mask, dtype=bool)
    if obj.ndim != 2 or not obj.any():
        raise ValueError("물체 마스크는 물체 픽셀이 하나 이상인 2차원 배열이어야 합니다.")
    pad = np.pad(obj, 1)
    approx = cv2.distanceTransform(pad.view(np.uint8), cv2.DIST_L2, cv2.DIST_MASK_PRECISE)
    top = float(approx.max())
    tol = 1e-4 * top + 1e-3
    ys, xs = np.nonzero(approx >= top - tol)        # 래스터 순서
    reach = int(math.ceil(top + tol)) + 1
    y0, x0 = max(int(ys.min()) - reach, 0), max(int(xs.min()) - reach, 0)
    y1, x1 = min(int(ys.max()) + reach + 1, pad.shape[0]), min(int(xs.max()) + reach + 1, pad.shape[1])
    exact = ndimage.distance_transform_edt(pad[y0:y1, x0:x1])
    vals = exact[ys - y0, xs - x0]
    i = int(np.argmax(vals))
    return int(xs[i]) - 1, int(ys[i]) - 1


def object_geometry(labels):
    """물체마다 경계 상자, 넓이(px), 번호 자리. 화면이 번호를 놓고 누른 자리를 고를 때 씁니다.

    매개변수: labels = 2차원 정수 라벨 영상(0 = 배경, 음수 없음). 바꾸지 않습니다.
    돌려주는 값: list[dict](번호가 작은 것부터, 라벨 0 은 없음)
        'label'   : 물체 번호(int)
        'bbox'    : [x, y, w, h] 원본 픽셀 좌표의 경계 상자(왼쪽 위 열·행, 가로·세로 픽셀 수)
        'area_px' : 물체 픽셀 수(int). 구멍과 구멍 안의 다른 물체는 넣지 않습니다(ImageJ Area 와 같음).
        'anchor'  : [x + 0.5, y + 0.5] 번호를 놓을 픽셀 중심. (x, y) 는 경계 상자 안에서 label_anchor 로 고른 픽셀.
    예외: ValueError(2차원이 아니거나 정수 배열이 아니거나 음수 번호).
    """
    arr = np.asarray(labels)
    if arr.ndim != 2:
        raise ValueError("라벨 영상은 2차원 배열이어야 합니다. 받은 배열의 모양: %s" % (arr.shape,))
    if arr.dtype == np.bool_:
        arr = arr.view(np.uint8)
    elif not np.issubdtype(arr.dtype, np.integer):
        raise ValueError("라벨 영상은 정수 배열이어야 합니다. 받은 자료형: %s" % arr.dtype)
    if arr.size == 0:
        return []
    if np.issubdtype(arr.dtype, np.signedinteger) and int(arr.min()) < 0:
        raise ValueError("라벨 영상에 음수 번호가 있습니다. 배경은 0, 물체는 양의 정수로 주십시오.")
    names = None
    if int(arr.max()) > _MAX_DIRECT_LABEL:
        values, inverse = np.unique(arr, return_inverse=True)
        arr = inverse.reshape(arr.shape).astype(np.int32)
        if values[0] != 0:
            arr += 1
            names = [0] + [int(v) for v in values]
        else:
            names = [int(v) for v in values]
    out = []
    for index, found in enumerate(ndimage.find_objects(arr)):
        if found is None:
            continue
        sy, sx = found
        label = index + 1
        obj = arr[sy, sx] == label
        cx, cy = label_anchor(obj)
        out.append({
            "label": names[label] if names is not None else label,
            "bbox": [int(sx.start), int(sy.start), int(sx.stop - sx.start), int(sy.stop - sy.start)],
            "area_px": int(np.count_nonzero(obj)),
            "anchor": [sx.start + cx + 0.5, sy.start + cy + 0.5],
        })
    return out


# ---------------------------------------------------------------------------
# 색 범주 겹쳐 보기(Phase 5 설계 2.4.2)
# ---------------------------------------------------------------------------

# 겹쳐 보기 그림의 가로·세로 상한(px). 피라미드 단계 가운데 가로·세로가 모두 이 값 이하인 첫 단계 크기로 만듭니다.
OVERLAY_MAX = 2048


def overlay_level(height, width, limit=OVERLAY_MAX):
    """겹쳐 보기 그림의 (단계 L, 세로, 가로): pyramid_shapes 가운데 가로·세로가 모두 limit 이하인 첫 단계.
    예: 14000×9900 → (3, 1750, 1238), 420×940 → (0, 420, 940)."""
    for level, (h, w) in enumerate(pyramid_shapes(height, width)):
        if h <= limit and w <= limit:
            return level, h, w
    shapes = pyramid_shapes(height, width)                 # 가장 작은 단계(타일 크기 이하라 여기 오지 않음)
    return len(shapes) - 1, shapes[-1][0], shapes[-1][1]


def overlay_sample_index(height, width, small_h, small_w):
    """단계 그림의 픽셀 (i, j) 가 고르는 원본 픽셀 한 점: (행 번호 (small_h,), 열 번호 (small_w,)).
    y = min(floor((i + 0.5)·H / h_L), H − 1), x 도 같은 꼴(가장 가까운 픽셀. 흐리지 않음). 정수 셈으로 구합니다."""
    i = np.arange(small_h, dtype=np.int64)
    j = np.arange(small_w, dtype=np.int64)
    rows = np.minimum(((2 * i + 1) * int(height)) // (2 * int(small_h)), int(height) - 1)
    cols = np.minimum(((2 * j + 1) * int(width)) // (2 * int(small_w)), int(width) - 1)
    return rows, cols


def category_overlay(category_labels, object_labels, first_rgb, background, limit=OVERLAY_MAX):
    """색 범주 겹쳐 보기 그림(RGBA uint8)과 단계 정보.

    category_labels : 원본 크기 범주 지도(classify_by_samples 의 labels, 값 = 범주 번호)
    object_labels   : 원본 크기 최종 물체 라벨(0 = 물체 밖)
    first_rgb       : 범주 번호마다 그 범주 첫 표본색 [r, g, b](목록. 표본이 없으면 None)
    background      : 범주 번호마다 배경 범주인지(bool 목록)
    칠하는 곳: 그 점이 물체 안(최종 라벨 > 0)이고 범주가 배경 범주가 아닐 때 그 범주의 첫 표본색 + 알파 255.
    그 밖(물체 밖, 배경 범주)은 알파 0(투명). 진하기는 넣지 않습니다(화면이 정함).
    표본색은 토큰이 아니라 잰 자료라 숫자 자료에서 팔레트를 만듭니다(DESIGN 2.4 '색 범주', 8장 2번).
    돌려주는 값: (rgba (h_L, w_L, 4) uint8, {'level', 'width', 'height'})
    """
    cat = np.asarray(category_labels)
    obj = np.asarray(object_labels)
    height, width = int(obj.shape[0]), int(obj.shape[1])
    level, small_h, small_w = overlay_level(height, width, limit)
    rows, cols = overlay_sample_index(height, width, small_h, small_w)
    n = len(first_rgb)
    pal = np.zeros((n, 4), np.uint8)
    for i in range(n):
        if background[i] or first_rgb[i] is None:
            continue
        pal[i, :3] = first_rgb[i]
        pal[i, 3] = 255
    small_cat = cat[rows[:, None], cols[None, :]]
    inside = obj[rows[:, None], cols[None, :]] > 0
    rgba = pal[small_cat]
    rgba[~inside] = 0
    return np.ascontiguousarray(rgba), {"level": int(level), "width": int(small_w), "height": int(small_h)}


def encode_png_rgba(rgba):
    """RGBA uint8 배열 → PNG 바이트(메모리 안 인코딩이라 한글 경로 함정과 무관)."""
    arr = np.asarray(rgba)
    if arr.ndim != 3 or arr.shape[2] != 4 or arr.dtype != np.uint8:
        raise ValueError("RGBA 그림은 (세로, 가로, 4) uint8 이어야 합니다. 받은 모양: %s %s" % (arr.shape, arr.dtype))
    ok, buf = cv2.imencode(".png", cv2.cvtColor(arr, cv2.COLOR_RGBA2BGRA))
    if not ok:
        raise ValueError("겹쳐 보기 그림을 PNG 로 만들지 못했습니다.")
    return buf.tobytes()
