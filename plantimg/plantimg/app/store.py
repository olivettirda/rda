"""라벨 영상 압축 보관(docs/PHASE4_PLAN.md 3장 '메모리', 4장 '분석 결과 보관본').

지금 보지 않는 사진의 라벨(int32)과 되돌리기용 앞 결과를 메모리에 작게 둡니다. 임시 폴더를 쓰지 않습니다.
- 가장 큰 번호가 65535 이하면 uint16, 넘으면 int32 로 바꿔 zlib 으로 압축합니다(little-endian).
- 되살리면 언제나 int32 이고, 원래 라벨과 값이 같습니다(np.array_equal).
- 큰 영상에서 한꺼번에 사본을 만들지 않도록 줄 묶음(약 400만 픽셀)씩 바꾸고 압축·해제합니다.
"""

import dataclasses
import zlib

import numpy as np

__all__ = ["PackedLabels", "pack_labels", "unpack_labels", "unpack_rows", "DEFAULT_LEVEL"]

DEFAULT_LEVEL = 1                 # zlib 압축 단계(1 = 빠름). 크기와 시간은 시험 보고에 잰 값을 적었습니다.
_CHUNK_PIXELS = 1 << 22
_U16_MAX = 65535
_I32_MAX = 2 ** 31 - 1


@dataclasses.dataclass(frozen=True)
class PackedLabels:
    """압축한 라벨. shape=(세로, 가로), dtype='<u2' 또는 '<i4'(보관한 자료형), max_label=가장 큰 번호,
    data=zlib 압축 바이트. nbytes 는 압축 바이트 수입니다."""
    shape: tuple
    dtype: str
    max_label: int
    data: bytes

    @property
    def nbytes(self):
        return len(self.data)


def _rows_per_chunk(width):
    return max(1, _CHUNK_PIXELS // max(1, width))


def pack_labels(labels, level=DEFAULT_LEVEL):
    """라벨 영상(2차원 정수, 0 = 배경, 음수 없음)을 압축합니다. 넘긴 배열은 바꾸지 않습니다.

    돌려주는 값: PackedLabels.
    예외: ValueError(2차원 정수 배열이 아님, 음수 번호, 번호가 2147483647 초과, level 이 0~9 밖).
    """
    arr = np.asarray(labels)
    if arr.ndim != 2:
        raise ValueError("라벨 영상은 2차원 배열이어야 합니다. 받은 배열의 모양: %s" % (arr.shape,))
    if arr.dtype == np.bool_:
        arr = arr.view(np.uint8)
    elif not np.issubdtype(arr.dtype, np.integer):
        raise ValueError("라벨 영상은 정수 배열이어야 합니다. 받은 자료형: %s" % arr.dtype)
    if not 0 <= int(level) <= 9:
        raise ValueError("압축 단계는 0~9 여야 합니다. 받은 값: %r" % (level,))
    lo = int(arr.min()) if arr.size else 0
    hi = int(arr.max()) if arr.size else 0
    if lo < 0:
        raise ValueError("라벨 영상에 음수 번호가 있습니다. 배경은 0, 물체는 양의 정수로 주십시오.")
    if hi > _I32_MAX:
        raise ValueError("라벨 번호 %d 가 int32 로 담을 수 있는 수보다 큽니다." % hi)
    dtype = "<u2" if hi <= _U16_MAX else "<i4"
    comp = zlib.compressobj(int(level))
    parts = []
    step = _rows_per_chunk(arr.shape[1])
    for r in range(0, arr.shape[0], step):
        parts.append(comp.compress(np.ascontiguousarray(arr[r:r + step], dtype=dtype).tobytes()))
    parts.append(comp.flush())
    return PackedLabels(shape=(int(arr.shape[0]), int(arr.shape[1])), dtype=dtype, max_label=hi,
                        data=b"".join(parts))


def unpack_labels(packed):
    """PackedLabels → int32 라벨 영상(새 배열).

    예외: ValueError(압축 자료가 깨졌거나 길이가 맞지 않음, 알 수 없는 자료형).
    """
    if not isinstance(packed, PackedLabels):
        raise ValueError("unpack_labels 에는 pack_labels 가 돌려준 PackedLabels 를 주십시오.")
    if packed.dtype not in ("<u2", "<i4"):
        raise ValueError("알 수 없는 보관 자료형입니다: %r" % (packed.dtype,))
    h, w = packed.shape
    out = np.empty((h, w), dtype=np.int32)
    item = np.dtype(packed.dtype).itemsize
    dec = zlib.decompressobj()
    pending = packed.data
    step = _rows_per_chunk(w)
    try:
        for r in range(0, h, step):
            rows = min(step, h - r)
            want = rows * w * item
            got = []
            have = 0
            while have < want:
                piece = dec.decompress(pending, want - have)
                pending = dec.unconsumed_tail
                if not piece:
                    raise ValueError("압축한 라벨이 예상보다 짧습니다.")
                got.append(piece)
                have += len(piece)
            out[r:r + rows] = np.frombuffer(b"".join(got), dtype=packed.dtype).reshape(rows, w)
        rest = dec.decompress(pending) + dec.flush()
    except zlib.error as e:
        raise ValueError("압축한 라벨을 풀지 못했습니다: %s" % e)
    if rest or not dec.eof or dec.unused_data:
        raise ValueError("압축한 라벨의 길이가 영상 크기와 맞지 않습니다.")
    return out


def unpack_rows(packed, r0, r1):
    """PackedLabels 에서 r0..r1-1 줄만 int32 로 돌려줍니다(새 배열, Phase 6 설계 2.10).

    zlib 흐름이 하나이므로 r0 앞부분도 풀지만, 버릴 바이트는 모아 두지 않습니다. r1 뒤는 풀지 않습니다.
    unpack_labels(packed)[r0:r1] 와 값이 같습니다.
    예외: ValueError(PackedLabels 가 아님, 줄 범위가 0 <= r0 <= r1 <= 세로 밖, 압축 자료가 깨졌거나 짧음).
    """
    if not isinstance(packed, PackedLabels):
        raise ValueError("unpack_rows 에는 pack_labels 가 돌려준 PackedLabels 를 주십시오.")
    if packed.dtype not in ("<u2", "<i4"):
        raise ValueError("알 수 없는 보관 자료형입니다: %r" % (packed.dtype,))
    h, w = packed.shape
    if (isinstance(r0, bool) or isinstance(r1, bool) or not isinstance(r0, (int, np.integer))
            or not isinstance(r1, (int, np.integer)) or not 0 <= r0 <= r1 <= h):
        raise ValueError("줄 범위는 0 <= r0 <= r1 <= %d 여야 합니다. 받은 값: r0=%r, r1=%r" % (h, r0, r1))
    r0, r1 = int(r0), int(r1)
    item = np.dtype(packed.dtype).itemsize
    out = np.empty((r1 - r0, w), dtype=np.int32)
    if r1 == r0 or w == 0:
        return out
    row_bytes = w * item
    skip = r0 * row_bytes
    want_end = r1 * row_bytes
    dec = zlib.decompressobj()
    pending = packed.data
    have = 0
    carry = b""                          # 아직 한 줄이 다 차지 않은 바이트
    filled = 0                           # out 에 채운 줄 수
    try:
        while have < want_end:
            piece = dec.decompress(pending, min(want_end - have, 1 << 24))
            pending = dec.unconsumed_tail
            if not piece:
                raise ValueError("압축한 라벨이 예상보다 짧습니다.")
            end = have + len(piece)
            if end > skip:
                buf = carry + piece[max(0, skip - have):]
                whole = len(buf) // row_bytes
                if whole:
                    out[filled:filled + whole] = np.frombuffer(buf[:whole * row_bytes],
                                                               dtype=packed.dtype).reshape(whole, w)
                    filled += whole
                carry = buf[whole * row_bytes:]
            have = end
    except zlib.error as e:
        raise ValueError("압축한 라벨을 풀지 못했습니다: %s" % e)
    return out
