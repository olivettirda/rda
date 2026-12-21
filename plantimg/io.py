"""영상 파일 읽기와 쓰기입니다(docs/SPEC.md 8장, 13장).

바깥에서는 plantimg.api 의 read_image, write_image 를 부릅니다. 이 파일에는 그 두 함수와,
읽을 때 무엇을 바꿨는지 함께 돌려주는 read_image_with_info 가 있습니다.

왜 cv2.imread / cv2.imwrite 를 쓰지 않는가
    Windows 에서 cv2.imread / cv2.imwrite 는 한글이 든 경로에서 실패할 수 있습니다
    (tools/check_cv2_korean_path.py 로 그 PC 에서 직접 확인할 수 있습니다).
    그래서 파일은 파이썬의 open() 으로 바이트를 읽고 쓰고, 풀기와 묶기만
    cv2.imdecode / cv2.imencode 에 맡깁니다. 파이썬의 open() 은 한글·공백·괄호가 든 경로를
    그대로 다룹니다.

읽기 규칙 한 줄 요약
    "파일에 저장된 픽셀 값을 그대로" 읽습니다. 방향 태그로 돌리지 않고, 감마·색 프로파일을
    적용하지 않고, 투명도로 색을 섞지 않습니다. 자세한 규칙은 read_image 의 설명에 있습니다.

이 세션(Linux, OpenCV 5.1.0, Pillow 13.0.0)에서 실행해 확인한 사실
    - cv2.imdecode 는 IMREAD_COLOR 이면 JPEG·PNG 의 EXIF 방향을 적용해 영상을 돌리고,
      IMREAD_UNCHANGED 이면 돌리지 않습니다. Pillow 의 Image.open 은 JPEG·PNG 에서 돌리지 않습니다.
    - TIFF 의 Orientation 태그(274)는 cv2.imdecode(IMREAD_UNCHANGED 포함)와 Pillow 가 둘 다
      적용합니다. ImageJ 1.54p 는 이 태그를 무시합니다(ij/io/TiffDecoder.java 561~563줄).
      그래서 TIFF 는 풀기 전에 메모리 사본에서 이 태그 값을 1(기본)로 바꿉니다.
    - TIFF 의 비결합 알파(ExtraSamples = 2)는 cv2.imdecode 가 색 값에 알파를 곱해 돌려줍니다.
      저장된 값을 그대로 얻으려고 메모리 사본에서 이 태그 값을 0(용도 미지정)으로 바꿉니다.
    - 16비트 영상을 IMREAD_COLOR 로 읽으면 형식마다 줄이는 방식이 다릅니다. 16비트 PNG 와 16비트
      회색조 TIFF 는 256 으로 나눈 몫(v // 256), 16비트 RGB TIFF 는 257 로 나눠 반올림한 값이
      나옵니다(0~65535 전체 값으로 확인). 그래서 IMREAD_UNCHANGED 로 16비트 값을 받은 뒤
      여기서 한 가지 규칙(v // 256)으로 직접 줄입니다.
    - '0 이 흰색'(PhotometricInterpretation = 0) 회색조 TIFF 는 cv2.imdecode 가 8비트·1비트일 때만
      뒤집어(255 - v) 돌려주고, 16비트는 저장값 그대로 돌려줍니다(압축 없음·Deflate, 두 바이트 순서,
      BigTIFF, 줄 묶음 여러 개로 확인). 비트 수와 무관하게 같은 규칙이 되도록 16비트는 여기서 뒤집습니다.
    - PNG 의 gAMA(감마) 청크는 cv2.imdecode 가 적용하지 않습니다(저장된 값 그대로).
    - 원본 파일은 읽기만 합니다. 위의 태그 바꾸기는 메모리 사본에만 합니다.
"""

from __future__ import annotations

import os
import struct
import warnings
from io import BytesIO

import cv2
import numpy as np

__all__ = [
    "read_image",
    "read_image_with_info",
    "read_image_size",
    "read_exif_camera",
    "write_image",
    "ImageReadError",
    "ImageNotFoundError",
    "ImageWriteError",
    "ImageValueChangeWarning",
    "JPEG_QUALITY_DEFAULT",
]

# 읽을 수 있는 형식(파일 내용의 첫 바이트로 판별합니다. 확장자는 보지 않습니다).
_READ_FORMATS = ("PNG", "TIFF", "JPEG", "BMP")

# 쓸 수 있는 확장자 -> cv2.imencode 에 넘기는 확장자
_WRITE_EXTENSIONS = {
    ".png": ".png",
    ".tif": ".tif",
    ".tiff": ".tif",
    ".jpg": ".jpg",
    ".jpeg": ".jpg",
    ".bmp": ".bmp",
}

# JPEG 저장 품질 기본값입니다. 색차 표본화는 4:4:4(줄이지 않음)로 씁니다.
# 근거: 낟알 영상에 굵기 2 px 의 색 윤곽선을 그린 QA 그림(1200 x 1600)을 저장했다가 다시 읽었을 때
# 픽셀 값의 최대 차이가 품질 95·4:2:0 에서 99, 품질 95·4:4:4 에서 24 였습니다(이 세션에서 측정).
# ImageJ 1.54p 도 품질 90 이상이면 색차 표본화를 줄이지 않습니다(ij/plugin/JpegWriter.java 80~84줄).
JPEG_QUALITY_DEFAULT = 95

# OpenCV 가 풀어 주는 영상의 최대 픽셀 수입니다(기본값 2^30 = 약 10억 7천만. 실행해서 확인:
# 32768 x 32768 은 읽히고 40000 x 30000 은 거절됩니다). 오류 문구를 알기 쉽게 하려고만 씁니다.
_OPENCV_MAX_PIXELS = 1 << 30

# TIFF 는 LZW(가로 차분 예측) 압축, 줄 묶음(strip)으로 씁니다. ImageJ 1.54p 의 TiffDecoder 가
# 여는 방식입니다(압축 5 와 Predictor 2 지원, 타일은 지원하지 않음. ij/io/TiffDecoder.java 501~540줄).
_TIFF_ROWS_PER_STRIP = 64


class ImageReadError(OSError, ValueError):
    """영상 파일을 읽지 못했을 때 내는 예외입니다.

    파일이 없거나, 비어 있거나, 깨졌거나, 영상이 아니거나, 지원하지 않는 형식일 때 냅니다.
    부르는 쪽에서 OSError 로 잡든 ValueError 로 잡든 잡히도록 두 예외를 모두 물려받았습니다.
    """


class ImageNotFoundError(ImageReadError, FileNotFoundError):
    """영상 파일이 그 경로에 없을 때 내는 예외입니다(FileNotFoundError 로도 잡힙니다)."""


class ImageWriteError(ValueError):
    """write_image 에 모르는 확장자나 모양·자료형이 틀린 배열을 넘겼을 때 내는 예외입니다."""


class ImageValueChangeWarning(UserWarning):
    """read_image 가 픽셀 값이 달라지는 변환(16비트 축소, 투명도 무시)을 했을 때 내는 경고입니다."""


# ---------------------------------------------------------------------------
# 파일 머리 정보 읽기(형식 판별, PNG 청크, JPEG 구획, TIFF 태그)
# plantimg/scale.py 의 해상도 읽기도 이 함수들을 씁니다.
# ---------------------------------------------------------------------------

_BMP_HEADER_SIZES = (12, 16, 40, 52, 56, 64, 108, 124)


def _sniff_format(head):
    """파일의 첫 바이트들로 형식 이름("PNG", "JPEG", "TIFF", "BMP")을 알아냅니다. 모르면 None."""
    if head[:8] == b"\x89PNG\r\n\x1a\n":
        return "PNG"
    if head[:3] == b"\xff\xd8\xff":
        return "JPEG"
    if head[:4] in (b"II*\x00", b"MM\x00*", b"II+\x00", b"MM\x00+"):
        return "TIFF"
    if head[:2] == b"BM" and len(head) >= 18:
        (header_size,) = struct.unpack("<I", head[14:18])
        if header_size in _BMP_HEADER_SIZES:
            return "BMP"
    return None


def _png_scan(fp, stop_at_idat=False):
    """PNG 청크를 차례로 훑어 IHDR, pHYs, eXIf 의 내용과 끝 청크(IEND) 유무를 돌려줍니다.

    stop_at_idat 가 참이면 픽셀 자료(IDAT)가 시작되는 곳에서 멈춥니다(pHYs 는 IDAT 앞에 옵니다).
    """
    out = {
        "width": None,
        "height": None,
        "bit_depth": None,
        "color_type": None,
        "phys": None,       # (가로 값, 세로 값, 단위)  단위 1 = 미터당 픽셀 수, 0 = 단위 없음
        "exif": None,       # eXIf 청크 내용(바이트)
        "has_iend": False,
    }
    fp.seek(8)
    while True:
        header = fp.read(8)
        if len(header) < 8:
            break
        length, ctype = struct.unpack(">I4s", header)
        if not ctype.isalpha():
            break  # 청크 이름은 영문자 네 글자입니다. 아니면 깨진 파일이므로 더 읽지 않습니다.
        data_start = fp.tell()
        if ctype == b"IHDR":
            data = fp.read(13)
            if len(data) == 13:
                w, h, bit_depth, color_type = struct.unpack(">IIBB", data[:10])
                out.update(width=w, height=h, bit_depth=bit_depth, color_type=color_type)
        elif ctype == b"pHYs" and length == 9:
            data = fp.read(9)
            if len(data) == 9:
                out["phys"] = struct.unpack(">IIB", data)
        elif ctype == b"eXIf":
            data = fp.read(length)
            if len(data) == length:
                out["exif"] = data
        elif ctype == b"IDAT" and stop_at_idat:
            break
        elif ctype == b"IEND":
            out["has_iend"] = True
            break
        fp.seek(data_start + length + 4)  # 내용과 CRC(4바이트)를 건너뜁니다.
    return out


# JPEG 의 프레임 머리(SOF) 표식들입니다(0xC4 DHT, 0xC8 JPG, 0xCC DAC 는 SOF 가 아닙니다).
_JPEG_SOF_MARKERS = frozenset(range(0xC0, 0xD0)) - {0xC4, 0xC8, 0xCC}
_JPEG_MAX_SKIP = 65536   # 구획 사이에 끼어 있어도 봐주는 군더더기 바이트 수


def _jpeg_scan(fp):
    """JPEG 구획을 픽셀 자료(SOS) 앞까지 훑어 JFIF 밀도, EXIF, 색 성분 수를 돌려줍니다."""
    out = {
        "jfif": None,        # (단위, 가로 밀도, 세로 밀도)  단위 0 = 없음, 1 = 인치당, 2 = cm당
        "exif": None,        # APP1 Exif 의 TIFF 구조 부분(바이트)
        "components": None,  # 색 성분 수(1 회색조, 3 컬러, 4 CMYK)
        "width": None,
        "height": None,
        "sos_offset": None,  # 픽셀 자료가 시작되는 구획의 위치
    }
    fp.seek(2)
    skipped = 0
    while True:
        b = fp.read(1)
        if not b:
            break
        if b != b"\xff":
            skipped += 1
            if skipped > _JPEG_MAX_SKIP:
                break  # 표식이 아닌 바이트가 너무 깁니다. 깨진 파일이므로 더 읽지 않습니다.
            continue
        m = fp.read(1)
        while m == b"\xff":  # 표식 앞의 채움 바이트
            m = fp.read(1)
        if not m:
            break
        marker = m[0]
        if marker in (0x00, 0x01, 0xD8) or 0xD0 <= marker <= 0xD7:
            continue  # 길이가 붙지 않는 표식
        if marker == 0xD9:  # EOI
            break
        length_bytes = fp.read(2)
        if len(length_bytes) < 2:
            break
        (seg_len,) = struct.unpack(">H", length_bytes)
        if seg_len < 2:
            break
        seg_start = fp.tell()
        if marker == 0xE0 and out["jfif"] is None:
            payload = fp.read(min(seg_len - 2, 14))
            if payload[:5] == b"JFIF\x00" and len(payload) >= 12:
                units = payload[7]
                xd, yd = struct.unpack(">HH", payload[8:12])
                out["jfif"] = (units, xd, yd)
        elif marker == 0xE1 and out["exif"] is None:
            payload = fp.read(seg_len - 2)
            if payload[:6] == b"Exif\x00\x00":
                out["exif"] = payload[6:]
        elif marker in _JPEG_SOF_MARKERS:
            payload = fp.read(6)
            if len(payload) == 6:
                _precision, h, w, ncomp = struct.unpack(">BHHB", payload)
                out.update(width=w, height=h, components=ncomp)
        elif marker == 0xDA:  # SOS: 여기부터 픽셀 자료
            out["sos_offset"] = seg_start - 4
            break
        fp.seek(seg_start + seg_len - 2)
    return out


# TIFF 자료형 번호 -> (struct 형식 글자, 바이트 수). 5·10 은 분수(분자, 분모)입니다.
_TIFF_TYPES = {
    1: ("B", 1), 2: ("c", 1), 3: ("H", 2), 4: ("I", 4), 5: ("II", 8),
    6: ("b", 1), 7: ("B", 1), 8: ("h", 2), 9: ("i", 4), 10: ("ii", 8),
    11: ("f", 4), 12: ("d", 8), 13: ("I", 4), 16: ("Q", 8), 17: ("q", 8), 18: ("Q", 8),
}
_TIFF_MAX_VALUES = 4096   # 이보다 값이 많은 태그(줄 묶음 위치 목록 등)는 값을 읽지 않습니다.
_TIFF_MAX_TEXT = 1 << 20  # 글자 태그(영상 설명 등)는 이 바이트 수까지 읽습니다.
_TIFF_MAX_PAGES = 100000


def _tiff_scan(fp, wanted, count_pages=True):
    """TIFF 머리와 첫 번째 IFD 를 읽어 wanted 에 든 태그의 값과 파일 안 위치를 돌려줍니다.

    돌려주는 dict: byteorder("<" 또는 ">"), bigtiff, n_pages,
    tags[번호] = {"type", "count", "pos"(값이 놓인 파일 위치), "values"(튜플. 분수는 (분자, 분모))}
    JPEG·PNG 안의 EXIF 도 같은 구조이므로 이 함수로 읽습니다. 구조가 틀리면 ValueError 를 냅니다.
    """
    fp.seek(0)
    head = fp.read(16)
    if head[:2] == b"II":
        bo = "<"
    elif head[:2] == b"MM":
        bo = ">"
    else:
        raise ValueError("TIFF 머리가 아닙니다.")
    if len(head) < 8:
        raise ValueError("TIFF 머리가 잘렸습니다.")
    (magic,) = struct.unpack(bo + "H", head[2:4])
    if magic == 42:
        big = False
        (ifd_offset,) = struct.unpack(bo + "I", head[4:8])
    elif magic == 43 and len(head) == 16:
        big = True
        (ifd_offset,) = struct.unpack(bo + "Q", head[8:16])
    else:
        raise ValueError("TIFF 머리가 아닙니다.")
    count_fmt, count_size = ("Q", 8) if big else ("H", 2)
    entry_size = 20 if big else 12
    inline_size = 8 if big else 4
    offset_fmt = "Q" if big else "I"

    def read_count(offset):
        fp.seek(offset)
        raw = fp.read(count_size)
        if len(raw) < count_size:
            raise ValueError("TIFF 의 태그 목록(IFD)이 파일 밖을 가리킵니다.")
        return struct.unpack(bo + count_fmt, raw)[0]

    n_entries = read_count(ifd_offset)
    if n_entries > 65535:
        raise ValueError("TIFF 의 태그 수가 비정상입니다.")
    entries_start = ifd_offset + count_size
    raw_entries = fp.read(n_entries * entry_size)
    if len(raw_entries) < n_entries * entry_size:
        raise ValueError("TIFF 의 태그 목록(IFD)이 잘렸습니다.")
    tags = {}
    for i in range(n_entries):
        e = raw_entries[i * entry_size:(i + 1) * entry_size]
        if big:
            tag, typ, count = struct.unpack(bo + "HHQ", e[:12])
        else:
            tag, typ, count = struct.unpack(bo + "HHI", e[:8])
        if tag not in wanted or typ not in _TIFF_TYPES or tag in tags:
            continue
        fmt, size = _TIFF_TYPES[typ]
        if count == 0 or count > (_TIFF_MAX_TEXT if typ == 2 else _TIFF_MAX_VALUES):
            continue
        total = size * count
        value_field = entries_start + i * entry_size + (12 if big else 8)
        if total <= inline_size:
            pos = value_field
            raw = e[(12 if big else 8):(12 if big else 8) + total]
        else:
            (pos,) = struct.unpack(bo + offset_fmt, e[(12 if big else 8):])
            fp.seek(pos)
            raw = fp.read(total)
            if len(raw) < total:
                continue
        if typ == 2:
            values = (raw,)
        else:
            flat = struct.unpack(bo + fmt * count, raw)
            if typ in (5, 10):
                values = tuple((flat[2 * k], flat[2 * k + 1]) for k in range(count))
            else:
                values = flat
        tags[tag] = {"type": typ, "count": count, "pos": pos, "values": values}

    n_pages = 1
    if count_pages:
        seen = {ifd_offset}
        offset = ifd_offset
        n = n_entries
        while n_pages < _TIFF_MAX_PAGES:
            fp.seek(offset + count_size + n * entry_size)
            raw = fp.read(inline_size)
            if len(raw) < inline_size:
                break
            (offset,) = struct.unpack(bo + offset_fmt, raw)
            if offset == 0 or offset in seen:
                break
            seen.add(offset)
            try:
                n = read_count(offset)
            except ValueError:
                break
            n_pages += 1
    return {"byteorder": bo, "bigtiff": big, "n_pages": n_pages, "tags": tags}


def read_image_size(path):
    """파일 머리만 읽어 영상의 (세로, 가로)를 돌려줍니다. 픽셀은 풀지 않습니다(DESIGN_P7 2.4 (가), C-09).

    PNG 는 IHDR, JPEG 는 프레임 머리(SOF), TIFF 는 첫 IFD 의 태그 256·257, BMP 는 머리의 가로·세로를 봅니다.
    파일이 없거나, 형식을 모르거나, 머리가 깨졌거나, 크기가 0 이하면 None 입니다. 예외를 내지 않습니다.
    EXIF 방향은 돌리지 않습니다(read_image 도 돌리지 않음). 메모리 주의를 셀 때만 씁니다.
    """
    try:
        with open(os.fspath(path), "rb") as fp:
            head = fp.read(32)
            fmt = _sniff_format(head)
            if fmt == "PNG":
                scan = _png_scan(fp, stop_at_idat=True)
                h, w = scan["height"], scan["width"]
            elif fmt == "JPEG":
                scan = _jpeg_scan(fp)
                h, w = scan["height"], scan["width"]
            elif fmt == "TIFF":
                tags = _tiff_scan(fp, {256, 257}, count_pages=False)["tags"]
                w = tags[256]["values"][0] if 256 in tags else None
                h = tags[257]["values"][0] if 257 in tags else None
            elif fmt == "BMP":
                (header_size,) = struct.unpack("<I", head[14:18])
                if header_size == 12:
                    if len(head) < 22:
                        return None
                    w, h = struct.unpack("<HH", head[18:22])
                else:
                    if len(head) < 26:
                        return None
                    w, h = struct.unpack("<ii", head[18:26])
                    h = abs(h)      # 음수면 위에서 아래로 적힌 BMP 입니다
            else:
                return None
    except (OSError, ValueError, struct.error, KeyError, IndexError, TypeError):
        return None
    if not isinstance(h, int) or not isinstance(w, int) or h <= 0 or w <= 0:
        return None
    return (int(h), int(w))


def _exif_orientation(exif_bytes):
    """EXIF 바이트(TIFF 구조)에서 방향 태그(274) 값을 꺼냅니다. 없거나 읽지 못하면 None."""
    if not exif_bytes:
        return None
    try:
        scan = _tiff_scan(BytesIO(exif_bytes), {274}, count_pages=False)
    except (ValueError, struct.error):
        return None
    entry = scan["tags"].get(274)
    if not entry or entry["type"] not in (1, 3, 4):
        return None
    return int(entry["values"][0])


# EXIF 의 카메라(Phase 9b F1, GrainShape 대조 보고서 9장). IFD0 의 제조사(Make 271)·모델(Model 272)과, Exif IFD(34665 가
# 가리키는 태그 목록)의 촬영 정보 태그 노출 시간(33434)·조리개(33437)·ISO(34855)·초점 거리(37386)를 봅니다.
# 제조사·모델 글이 있고 촬영 정보 태그가 하나라도 있으면 카메라 사진으로 봅니다. 촬영 정보까지 보는 까닭: 스캐너 프로그램도
# EXIF 에 제조사·모델(스캐너 이름)과 dpi 를 적을 수 있는데, 그 dpi 는 실제 스캔 해상도입니다. 스캐너는 노출 시간·조리개·
# 초점 거리를 적지 않으므로 이것으로 가릅니다.
_EXIF_MAKE = 271
_EXIF_MODEL = 272
_EXIF_IFD_POINTER = 34665
_EXIF_CAPTURE_TAGS = frozenset({33434, 33437, 34855, 37386})
_EXIF_IFD_MAX_ENTRIES = 1000     # Exif IFD 의 태그 수가 이보다 많으면 깨진 것으로 봅니다
EXIF_CAMERA_MAX_CHARS = 80       # 카메라 이름 글의 최대 길이(화면·기록에 그대로 쓰므로 길이를 막습니다)


def _exif_text(entry):
    """EXIF 글 태그(자료형 2) → 한 줄 글(NUL 뒤는 버림, 탭·줄바꿈은 빈칸, 다른 제어 글자는 뺌, 빈칸은 하나로, 앞뒤 빈칸 뺌).
    없거나 글이 아니면 ''."""
    if not entry or entry["type"] != 2 or not entry["values"]:
        return ""
    raw = entry["values"][0].split(b"\x00", 1)[0]
    text = raw.decode("utf-8", errors="replace")
    text = "".join(ch if ch.isprintable() else (" " if ch.isspace() else "") for ch in text)
    return " ".join(text.split())


def _exif_ifd_tag_numbers(fp, byteorder, offset):
    """EXIF(TIFF 구조) 안 offset 에 놓인 태그 목록(IFD)의 태그 번호 집합. 읽지 못하면 빈 집합."""
    fp.seek(offset)
    raw = fp.read(2)
    if len(raw) < 2:
        return frozenset()
    (n,) = struct.unpack(byteorder + "H", raw)
    if n > _EXIF_IFD_MAX_ENTRIES:
        return frozenset()
    entries = fp.read(12 * n)
    if len(entries) < 12 * n:
        return frozenset()
    return frozenset(struct.unpack(byteorder + "H", entries[12 * i:12 * i + 2])[0] for i in range(n))


def _exif_camera(exif_bytes):
    """EXIF 바이트(TIFF 구조)에서 카메라 '제조사 모델' 글을 꺼냅니다(Phase 9b F1). 카메라가 아니거나 읽지 못하면 None.

    카메라 = 제조사·모델 글이 하나라도 있고 Exif IFD 에 촬영 정보 태그(노출 시간·조리개·ISO·초점 거리)가 하나라도 있음.
    모델 글이 제조사 글로 시작하면(예: 'Canon' + 'Canon EOS R5') 모델 글만 씁니다. 글은 EXIF_CAMERA_MAX_CHARS 자에서 자릅니다.
    """
    if not exif_bytes:
        return None
    fp = BytesIO(exif_bytes)
    try:
        scan = _tiff_scan(fp, {_EXIF_MAKE, _EXIF_MODEL, _EXIF_IFD_POINTER}, count_pages=False)
        make = _exif_text(scan["tags"].get(_EXIF_MAKE))
        model = _exif_text(scan["tags"].get(_EXIF_MODEL))
        if not (make or model):
            return None
        pointer = scan["tags"].get(_EXIF_IFD_POINTER)
        if not pointer or pointer["type"] not in (4, 13) or not pointer["values"]:
            return None
        tags = _exif_ifd_tag_numbers(fp, scan["byteorder"], int(pointer["values"][0]))
    except (ValueError, struct.error):
        return None
    if not tags & _EXIF_CAPTURE_TAGS:
        return None
    if make and model.lower().startswith(make.lower()):
        name = model
    else:
        name = " ".join(part for part in (make, model) if part)
    return name[:EXIF_CAMERA_MAX_CHARS].rstrip()


def read_exif_camera(path):
    """파일 머리의 EXIF 에서 카메라 '제조사 모델' 글을 읽습니다(Phase 9b F1). 카메라 사진이 아니면 None 입니다.

    JPEG(APP1 Exif 조각)와 PNG(eXIf 청크)의 EXIF 를 봅니다. TIFF·BMP 는 None 입니다(TIFF 의 해상도는 '파일에 적힌 dpi'
    로 따로 다룹니다). 픽셀은 풀지 않고, 파일은 읽기만 합니다. 파일이 없거나 깨졌어도 예외를 내지 않고 None 입니다.
    카메라로 보는 조건은 _exif_camera 의 설명에 있습니다.
    """
    try:
        with open(os.fspath(path), "rb") as fp:
            fmt = _sniff_format(fp.read(32))
            if fmt == "JPEG":
                exif = _jpeg_scan(fp)["exif"]
            elif fmt == "PNG":
                exif = _png_scan(fp)["exif"]
            else:
                return None
    except (OSError, ValueError, struct.error, TypeError):
        return None
    return _exif_camera(exif)


# ---------------------------------------------------------------------------
# 읽기
# ---------------------------------------------------------------------------

def _path_str(path, what):
    """경로 인자를 문자열로 바꿉니다(str, pathlib.Path 를 받습니다)."""
    try:
        p = os.fspath(path)
    except TypeError:
        raise TypeError(f"{what} 경로는 문자열이나 pathlib.Path 로 주십시오: {path!r}") from None
    if isinstance(p, bytes):
        p = os.fsdecode(p)
    return p


def _load_bytes(p):
    """파일 전체를 바이트로 읽습니다. 파이썬의 open() 을 쓰므로 한글 경로에서도 됩니다."""
    if os.path.isdir(p):
        raise ImageReadError(f"영상 파일이 아니라 폴더입니다: {p}")
    try:
        with open(p, "rb") as f:
            return f.read()
    except FileNotFoundError:
        raise ImageNotFoundError(f"영상 파일을 찾을 수 없습니다: {p}") from None
    except OSError as e:
        raise ImageReadError(f"영상 파일을 열지 못했습니다: {p} ({e})") from e


def _first_value(scan, tag):
    entry = scan["tags"].get(tag)
    if not entry or not entry["values"]:
        return None
    return entry["values"][0]


def _neutralize_tiff_tags(data, scan):
    """디코더가 픽셀을 바꾸게 만드는 TIFF 태그 두 가지를 메모리 사본에서 무력화합니다.

    - Orientation(274)이 1 이 아니면 1 로: 디코더가 영상을 돌리거나 뒤집지 않게 합니다.
    - ExtraSamples(338)의 2(비결합 알파)는 0(용도 미지정)으로: 디코더가 색에 알파를 곱하지 않게 합니다.
    바꿀 것이 없으면 받은 바이트를 그대로 돌려줍니다. 디스크의 원본 파일은 건드리지 않습니다.
    """
    bo = scan["byteorder"]
    edits = []
    ori = scan["tags"].get(274)
    if ori and ori["type"] in (1, 3, 4) and ori["values"][0] != 1:
        fmt, _size = _TIFF_TYPES[ori["type"]]
        edits.append((ori["pos"], struct.pack(bo + fmt, 1)))
    extra = scan["tags"].get(338)
    if extra and extra["type"] in (1, 3, 4):
        fmt, size = _TIFF_TYPES[extra["type"]]
        for i, v in enumerate(extra["values"]):
            if v == 2:
                edits.append((extra["pos"] + i * size, struct.pack(bo + fmt, 0)))
    if not edits:
        return data
    buf = bytearray(data)
    for pos, raw in edits:
        if pos + len(raw) <= len(buf):
            buf[pos:pos + len(raw)] = raw
    return buf


# 읽을 수 있는 TIFF 색 해석 방식(PhotometricInterpretation):
# 0 '0 이 흰색', 1 '0 이 검정', 2 RGB, 3 팔레트, 6 YCbCr(JPEG 압축 TIFF)
_TIFF_PHOTOMETRIC_OK = (0, 1, 2, 3, 6)


def _inspect(fmt, data, p):
    """풀기 전에 파일 구조를 확인합니다. (디코더에 넘길 바이트, 알아낸 정보)를 돌려줍니다."""
    meta = {"orientation": None, "n_pages": 1, "palette": False, "one_bit": False,
            "white_is_zero": False, "tiff_samples": None, "width": None, "height": None, "exif_camera": None}
    buf = data
    if fmt == "PNG":
        scan = _png_scan(BytesIO(data))
        if scan["width"] is None:
            raise ImageReadError(f"PNG 머리(IHDR)를 읽지 못했습니다. 파일이 깨진 것 같습니다: {p}")
        if not scan["has_iend"]:
            raise ImageReadError(f"PNG 파일이 중간에 끊겼습니다(끝 표시 IEND 가 없습니다): {p}")
        meta["orientation"] = _exif_orientation(scan["exif"])
        meta["exif_camera"] = _exif_camera(scan["exif"])
        meta["width"], meta["height"] = scan["width"], scan["height"]
        meta["palette"] = scan["color_type"] == 3
        meta["one_bit"] = scan["bit_depth"] == 1
    elif fmt == "JPEG":
        scan = _jpeg_scan(BytesIO(data))
        if scan["components"] is None or scan["sos_offset"] is None:
            raise ImageReadError(f"JPEG 구조를 읽지 못했습니다. 파일이 깨진 것 같습니다: {p}")
        if scan["components"] == 4:
            raise ImageReadError(
                "CMYK(4색) JPEG 은 읽지 않습니다. 색을 RGB 로 바꾸는 방법이 프로그램마다 달라 "
                f"값이 달라지기 때문입니다. RGB 로 다시 저장해 주십시오: {p}")
        if data.find(b"\xff\xd9", scan["sos_offset"]) < 0:
            raise ImageReadError(f"JPEG 파일이 중간에 끊겼습니다(끝 표시 EOI 가 없습니다): {p}")
        meta["orientation"] = _exif_orientation(scan["exif"])
        meta["exif_camera"] = _exif_camera(scan["exif"])
        meta["width"], meta["height"] = scan["width"], scan["height"]
    elif fmt == "TIFF":
        try:
            scan = _tiff_scan(BytesIO(data), {256, 257, 258, 262, 274, 277, 338})
        except (ValueError, struct.error) as e:
            raise ImageReadError(f"TIFF 구조를 읽지 못했습니다. 파일이 깨진 것 같습니다: {p} ({e})") from None
        photometric = _first_value(scan, 262)
        if photometric is not None and photometric not in _TIFF_PHOTOMETRIC_OK:
            kind = "CMYK(4색)" if photometric == 5 else f"색 해석 방식 {photometric}"
            raise ImageReadError(
                f"이 TIFF({kind})는 읽지 않습니다. 회색조·RGB·팔레트 TIFF 로 다시 저장해 주십시오: {p}")
        orientation = _first_value(scan, 274)
        meta["orientation"] = int(orientation) if isinstance(orientation, int) else None
        meta["n_pages"] = scan["n_pages"]
        meta["palette"] = photometric == 3
        meta["white_is_zero"] = photometric == 0
        meta["one_bit"] = _first_value(scan, 258) == 1
        samples = _first_value(scan, 277)
        meta["tiff_samples"] = int(samples) if isinstance(samples, int) else None
        width, height = _first_value(scan, 256), _first_value(scan, 257)
        if isinstance(width, int) and isinstance(height, int):
            meta["width"], meta["height"] = width, height
        buf = _neutralize_tiff_tags(data, scan)
    return buf, meta


def _decode(buf, p, width=None, height=None):
    """바이트를 cv2.imdecode(IMREAD_UNCHANGED)로 풉니다. 실패하면 예외를 냅니다."""
    detail = ""
    try:
        arr = cv2.imdecode(np.frombuffer(buf, dtype=np.uint8), cv2.IMREAD_UNCHANGED)
    except cv2.error as e:
        arr = None
        detail = f" ({str(e).strip().splitlines()[-1][:200]})"
    if arr is None:
        if width and height and width * height > _OPENCV_MAX_PIXELS:
            raise ImageReadError(
                f"영상이 너무 커서 읽지 못했습니다({width} x {height} = 약 {width * height / 1e8:.1f}억 픽셀). "
                f"읽을 수 있는 크기는 약 {_OPENCV_MAX_PIXELS / 1e8:.1f}억 픽셀까지입니다: {p}")
        raise ImageReadError(
            f"영상을 풀지 못했습니다. 파일이 깨졌거나 지원하지 않는 저장 방식입니다: {p}{detail}")
    return arr


def read_image_with_info(path):
    """영상을 읽어 (rgb, info) 를 돌려줍니다. rgb 는 read_image 와 같고, info 는 무엇을 했는지입니다.

    화면이나 분석 조건 기록에서 "이 영상은 읽을 때 이렇게 바뀌었습니다"를 보여 줄 때 씁니다.
    변환 규칙은 read_image 의 설명에 있습니다.

    info 의 항목
        path            읽은 경로(문자열)
        format          "PNG", "TIFF", "JPEG", "BMP" 중 하나(파일 내용으로 판별)
        height, width   돌려준 배열의 크기
        source_dtype    파일에 저장된 자료형("uint8" 또는 "uint16")
        source_channels 디코더가 준 채널 수(1 회색조, 2 회색조+알파, 3 컬러, 4 컬러+알파)
        source_value_range  16비트 영상일 때 원본 색 값의 (최솟값, 최댓값). 8비트면 None
        n_pages         TIFF 의 쪽 수(다른 형식은 1). 첫 쪽만 읽습니다
        orientation_tag 파일에 적힌 방향 태그 값(EXIF 또는 TIFF 274). 없으면 None. 적용하지 않습니다
        exif_camera     EXIF 에 적힌 카메라 '제조사 모델' 글(JPEG·PNG 의 EXIF 에 제조사·모델과 촬영 정보가 있을 때,
                        Phase 9b F1). 카메라 사진이 아니거나 EXIF 가 없으면 None. read_exif_camera 와 같은 값입니다
        conversions     (H, W, 3) uint8 로 맞추려고 한 변환 전부(한국어 문장 목록)
        value_changes   그중 픽셀 값이 달라지거나 정보가 줄어든 변환(16비트 축소, 투명도 무시)
        notes           값은 그대로지만 알아 둘 점(방향 태그를 적용하지 않음, 여러 쪽 중 첫 쪽 등)
    """
    p = _path_str(path, "읽을 영상")
    data = _load_bytes(p)
    if len(data) == 0:
        raise ImageReadError(f"빈 파일입니다(0 바이트): {p}")
    fmt = _sniff_format(data[:32])
    if fmt is None:
        raise ImageReadError(
            f"영상 파일이 아니거나 지원하지 않는 형식입니다(PNG, TIFF, JPEG, BMP 만 읽습니다): {p}")
    buf, meta = _inspect(fmt, data, p)
    arr = _decode(buf, p, meta["width"], meta["height"])
    del buf, data

    channels = 1 if arr.ndim == 2 else (arr.shape[2] if arr.ndim == 3 else 0)
    if channels not in (1, 2, 3, 4):
        raise ImageReadError(f"채널 수가 {channels} 인 영상은 읽지 않습니다: {p}")
    if arr.dtype == np.uint8:
        max_value = 255
    elif arr.dtype == np.uint16:
        max_value = 65535
    else:
        raise ImageReadError(
            f"픽셀 자료형이 {arr.dtype} 인 영상은 읽지 않습니다(8비트·16비트 부호 없는 정수만 읽습니다). "
            f"8비트 또는 16비트로 다시 저장해 주십시오: {p}")
    source_dtype = str(arr.dtype)
    if arr.ndim == 3 and channels == 1:
        arr = arr[..., 0]

    conversions = []
    value_changes = []
    notes = []

    has_alpha = channels in (2, 4)
    alpha_min = int(arr[..., -1].min()) if has_alpha else None

    value_range = None
    if arr.dtype == np.uint16:
        color = arr[..., :-1] if has_alpha else arr
        value_range = (int(color.min()), int(color.max()))
        np.right_shift(arr, 8, out=arr)
        arr = arr.astype(np.uint8)
        if meta["white_is_zero"]:
            # 디코더(OpenCV)는 '0 이 흰색' TIFF 를 8비트·1비트일 때만 뒤집어 주고, 16비트는 저장값
            # 그대로 줍니다. 비트 수와 무관하게 같은 규칙(보이는 밝기 = 최댓값 - 저장값)이 되도록
            # 16비트는 여기서 뒤집습니다. (65535 - v) // 256 은 255 - (v // 256) 과 항상 같으므로
            # 줄인 뒤에 뒤집어도 값이 같습니다. 알파 채널은 밝기가 아니므로 건드리지 않습니다.
            color8 = arr[..., :-1] if has_alpha else arr
            np.subtract(255, color8, out=color8)
        msg = ("16비트 값을 256 으로 나눈 몫(상위 8비트)으로 줄였습니다. "
               f"원본 값의 범위는 {value_range[0]}~{value_range[1]} 입니다.")
        if value_range[1] < 4096:
            msg += (" 최댓값이 4096 보다 작습니다. 10비트·12비트 자료를 16비트 파일에 담은 영상이면 "
                    + ("매우 밝게 읽힙니다('0 이 흰색' 저장 방식이라 작은 값이 밝습니다)."
                       if meta["white_is_zero"] else "매우 어둡게 읽힙니다."))
        conversions.append(msg)
        value_changes.append(msg)

    if channels == 1:
        rgb = cv2.cvtColor(arr, cv2.COLOR_GRAY2RGB)
        conversions.append("회색조 영상을 R = G = B 로 복사해 3채널로 만들었습니다(값은 그대로입니다).")
    elif channels == 2:
        rgb = cv2.cvtColor(np.ascontiguousarray(arr[..., 0]), cv2.COLOR_GRAY2RGB)
        conversions.append("회색조 영상을 R = G = B 로 복사해 3채널로 만들었습니다(값은 그대로입니다).")
    elif channels == 3:
        rgb = cv2.cvtColor(arr, cv2.COLOR_BGR2RGB)
    else:
        rgb = cv2.cvtColor(arr, cv2.COLOR_BGRA2RGB)
    del arr

    if has_alpha:
        if alpha_min < max_value:
            msg = ("알파(투명도) 채널을 버리고 저장된 색 값을 그대로 썼습니다. 투명하거나 반투명한 픽셀이 "
                   "있어서, 투명한 곳을 배경색에 섞어 보여 주는 프로그램과 색이 다르게 보일 수 있습니다"
                   "(ImageJ 는 PNG 의 투명한 곳을 흰색에 섞습니다).")
            conversions.append(msg)
            value_changes.append(msg)
        else:
            conversions.append("알파(투명도) 채널을 버렸습니다. 모든 픽셀이 불투명해서 색은 그대로입니다.")
    if meta["palette"]:
        conversions.append("팔레트(색 번호) 영상을 팔레트에 적힌 색으로 바꿨습니다(색 값은 그대로입니다).")
    if meta["one_bit"]:
        conversions.append("1비트(흑백 두 값) 영상을 0 과 255 로 바꿨습니다.")
    if meta["white_is_zero"]:
        # 8비트·1비트는 디코더가, 16비트는 위에서 뒤집었습니다. 어느 쪽이든 실제로 뒤집힌 뒤입니다.
        conversions.append("TIFF 의 '0 이 흰색' 저장 방식을 화면에 보이는 밝기(0 = 검정)로 바꿨습니다.")
    if fmt == "TIFF" and meta["tiff_samples"] in (2, 4) and not has_alpha:
        notes.append("TIFF 의 추가 채널(알파 등)은 읽지 않았습니다. 색 값은 저장된 그대로입니다.")
    ori = meta["orientation"]
    if ori is not None and ori != 1:
        notes.append(
            f"파일에 방향 태그({ori})가 있지만 적용하지 않고 저장된 픽셀 순서대로 읽었습니다"
            "(ImageJ 기본 동작과 같습니다). 사진 보기 프로그램에서는 돌아가거나 뒤집혀 보일 수 있습니다.")
    if meta["n_pages"] > 1:
        notes.append(f"TIFF 에 {meta['n_pages']}쪽이 들어 있습니다. 첫 쪽만 읽었습니다.")

    info = {
        "path": p,
        "format": fmt,
        "height": int(rgb.shape[0]),
        "width": int(rgb.shape[1]),
        "source_dtype": source_dtype,
        "source_channels": int(channels),
        "source_value_range": value_range,
        "n_pages": int(meta["n_pages"]),
        "orientation_tag": ori,
        "exif_camera": meta["exif_camera"],
        "conversions": conversions,
        "value_changes": value_changes,
        "notes": notes,
    }
    return rgb, info


def read_image(path):
    """영상 파일을 읽어 (H, W, 3) uint8 RGB numpy 배열로 돌려줍니다.

    한글·공백·괄호가 든 경로와 파일 이름에서 동작합니다. PNG, TIFF, JPEG, BMP 를 읽습니다.
    형식은 확장자가 아니라 파일 내용(첫 바이트)으로 판별합니다. 돌려주는 배열은 새로 만든
    배열이라 고쳐 써도 원본 파일과 무관합니다. 원본 파일은 읽기만 합니다.

    (H, W, 3) uint8 로 맞추는 규칙
        값이 그대로인 것
        - 8비트 RGB: 저장된 값 그대로.
        - 8비트 회색조: R = G = B = 회색 값.
        - 팔레트(색 번호) 영상: 팔레트에 적힌 색.
        - 1비트 영상: 0 과 255.
        저장값을 뒤집어 읽는 것(경고는 내지 않고 read_image_with_info 의 conversions 에만 적습니다)
        - '0 이 흰색'(WhiteIsZero)으로 저장된 회색조 TIFF: 비트 수(1·8·16)와 무관하게 화면에 보이는
          밝기로 읽습니다. 8비트는 255 - 저장값, 16비트는 (65535 - 저장값) // 256 입니다.
          ImageJ 1.54p 는 저장값을 그대로 두고 반전 표시(LUT)로만 보여 주므로(ij/io/TiffDecoder.java
          423줄, ij/io/FileOpener.java 509~514줄) ImageJ 의 회색 값과는 뒤집힌 관계입니다.
        값이 달라지거나 정보가 줄어드는 것(ImageValueChangeWarning 경고를 냅니다)
        - 16비트(회색조·RGB): 256 으로 나눈 몫, 곧 상위 8비트만 남깁니다(v // 256).
          0~255 → 0, 256~511 → 1, …, 65280~65535 → 255. 영상 내용에 따라 달라지지 않는 고정 규칙입니다.
          ImageJ 는 16비트를 그대로 열고, 8비트로 바꿀 때는 그 영상의 표시 범위에 맞춰 늘이므로
          (영상마다 달라짐) ImageJ 에서 8비트로 바꾼 값과는 같지 않습니다.
          12비트 자료를 16비트 파일에 담은 영상(최댓값 4095)은 매우 어둡게 읽히니 주의하십시오.
        - 알파(투명도)가 있는 영상: 알파를 버리고 저장된 색 값을 그대로 씁니다(배경색에 섞지 않습니다).
          투명한 픽셀이 실제로 있을 때만 경고합니다. ImageJ 1.54p 는 PNG 의 투명한 곳을 흰색에 섞어
          열기 때문에(ij/io/Opener.java 762~771줄) 그런 영상에서는 ImageJ 와 색이 다릅니다.
          TIFF 의 알파는 ImageJ 도 무시합니다(ij/io/ImageReader.java 418~423줄 'ignore alfa byte').
        읽지 않고 예외를 내는 것
        - CMYK 영상, 32비트 정수·실수 영상, 부호 있는 16비트 영상. RGB·회색조 8/16비트로 다시 저장해 주십시오.

    방향 태그(EXIF Orientation, TIFF Orientation)는 적용하지 않습니다
        파일에 저장된 픽셀 순서 그대로 돌려줍니다. 근거는 세 가지입니다.
        (1) ImageJ 1.54p 는 TIFF 의 방향 태그를 무시하고, JPEG 은 Exif_Reader 플러그인을 따로 넣었을
            때만 돌립니다(ij/io/Opener.java 716~745줄, ij/plugin/ImageInfo.java 91~123줄).
            기본 설치의 ImageJ 와 픽셀 좌표가 같아야 무게중심(X, Y) 같은 값이 맞습니다.
        (2) 평판 스캐너 영상에는 방향 태그가 없거나 1 이어서 차이가 없습니다.
        (3) 면적·길이·둘레는 회전해도 같은 값입니다.
        휴대전화로 세워 찍은 사진은 사진 보기 프로그램과 달리 누워 보일 수 있습니다.
        태그 값은 read_image_with_info 의 info["orientation_tag"] 에서 볼 수 있습니다.

    그 밖에
        - 여러 쪽이 든 TIFF 는 첫 쪽만 읽습니다.
        - JPEG 은 손실 압축이라 저장하기 전의 값과 조금 다릅니다(파일에 든 값은 그대로 읽습니다).
        - 무엇이 바뀌었는지 문장으로 받으려면 read_image_with_info 를 쓰십시오.

    예외
        ImageNotFoundError(FileNotFoundError)  파일이 없을 때
        ImageReadError(OSError 이면서 ValueError)  폴더, 빈 파일, 깨진 파일, 영상이 아닌 파일,
            지원하지 않는 형식일 때. None 을 돌려주지 않습니다.
    """
    rgb, info = read_image_with_info(path)
    if info["value_changes"]:
        warnings.warn(
            ImageValueChangeWarning(
                f"{info['path']} 을(를) 읽으면서 값이 달라지는 변환을 했습니다: "
                + " / ".join(info["value_changes"])),
            stacklevel=2,
        )
    return rgb


# ---------------------------------------------------------------------------
# 쓰기
# ---------------------------------------------------------------------------

# write_image 의 dpi 로 받는 해상도의 범위(정수 dpi). OpenCV 가 TIFF 해상도 값을 정수로만 받습니다.
_WRITE_DPI_MAX = 1000000


def _check_write_dpi(dpi, cv_ext):
    """write_image 의 dpi 를 확인해 정수로 돌려줍니다(None 이면 None). TIFF 가 아니면 ImageWriteError."""
    if dpi is None:
        return None
    if isinstance(dpi, bool) or not isinstance(dpi, (int, np.integer)) or not 1 <= int(dpi) <= _WRITE_DPI_MAX:
        raise ImageWriteError(
            f"dpi 는 1~{_WRITE_DPI_MAX} 의 정수여야 합니다(받은 것: {dpi!r}). 600 dpi 이면 600 을 주십시오.")
    if cv_ext != ".tif":
        raise ImageWriteError(
            "해상도(dpi)는 TIFF(.tif, .tiff)에만 적을 수 있습니다. 다른 형식이면 dpi 를 빼고 저장해 주십시오.")
    if not all(hasattr(cv2, n) for n in ("IMWRITE_TIFF_RESUNIT", "IMWRITE_TIFF_XDPI", "IMWRITE_TIFF_YDPI")):
        raise ImageWriteError("이 OpenCV 판은 TIFF 에 해상도를 적지 못합니다(IMWRITE_TIFF_XDPI 없음).")
    return int(dpi)


def _encode_params(cv_ext, jpeg_quality, dpi=None):
    """형식별 cv2.imencode 설정입니다. 이 OpenCV 판에 없는 설정 이름은 건너뜁니다(dpi 는 _check_write_dpi 가 확인)."""
    params = []
    if cv_ext == ".jpg":
        params += [cv2.IMWRITE_JPEG_QUALITY, int(jpeg_quality)]
        if hasattr(cv2, "IMWRITE_JPEG_SAMPLING_FACTOR") and hasattr(cv2, "IMWRITE_JPEG_SAMPLING_FACTOR_444"):
            params += [cv2.IMWRITE_JPEG_SAMPLING_FACTOR, cv2.IMWRITE_JPEG_SAMPLING_FACTOR_444]
    elif cv_ext == ".tif":
        if hasattr(cv2, "IMWRITE_TIFF_COMPRESSION"):
            params += [cv2.IMWRITE_TIFF_COMPRESSION, 5]  # 5 = LZW
        if hasattr(cv2, "IMWRITE_TIFF_ROWSPERSTRIP"):
            params += [cv2.IMWRITE_TIFF_ROWSPERSTRIP, _TIFF_ROWS_PER_STRIP]
        if dpi is not None:
            # 해상도 단위 2 = 인치(TIFF ResolutionUnit). XResolution·YResolution 에 dpi/1 로 적힙니다.
            params += [cv2.IMWRITE_TIFF_RESUNIT, 2, cv2.IMWRITE_TIFF_XDPI, int(dpi), cv2.IMWRITE_TIFF_YDPI, int(dpi)]
    return params


def write_image(path, rgb, *, jpeg_quality=JPEG_QUALITY_DEFAULT, dpi=None):
    """(H, W, 3) uint8 RGB 배열을 영상 파일로 저장합니다. 형식은 확장자로 정합니다.

    한글·공백·괄호가 든 경로와 파일 이름에서 동작합니다.

    확장자(대소문자 구분 없음)
        .png          무손실. 다시 읽으면 완전히 같습니다.
        .tif, .tiff   무손실(LZW 압축, 줄 묶음 저장). 다시 읽으면 완전히 같습니다.
        .bmp          무손실(압축 없음). 다시 읽으면 완전히 같습니다.
        .jpg, .jpeg   손실 압축. 품질 jpeg_quality(기본 95), 색차 표본화 4:4:4. 다시 읽으면 조금 다릅니다.
                      계측에 다시 쓸 영상은 JPEG 으로 저장하지 마십시오.

    정한 동작
        - 상위 폴더가 없으면 만듭니다(결과 폴더 results/<날짜>/QA/ 처럼 깊은 경로에 바로 쓰기 위해서입니다).
        - 같은 이름의 파일이 있으면 덮어씁니다. 원본 사진을 덮어쓰지 않는 것은 부르는 쪽의 책임입니다
          (결과는 항상 별도 결과 폴더에 씁니다).
        - 같은 폴더의 임시 파일(이름 끝 .part)에 다 쓴 뒤 이름을 바꿉니다. 쓰다가 실패해도
          반쯤 쓰인 파일이 목적 이름으로 남지 않습니다.
        - 해상도(dpi) 정보는 dpi 를 주지 않으면(기본 None) 파일에 적지 않습니다(예전과 같은 파일).
          dpi(1 이상의 정수)를 주면 TIFF 에 해상도 태그(ResolutionUnit = 인치, XResolution = YResolution = dpi)를
          적습니다. plantimg.scale.read_dpi 로 다시 읽으면 (dpi, dpi) 입니다. TIFF 가 아닌 형식에 dpi 를 주면
          ImageWriteError 입니다(OpenCV 가 PNG·JPEG·BMP 에는 해상도를 적지 못합니다). SG 4단계(2026-12-10)에서
          대조용 도형 TIFF(tools/sg_shapes_tiff.py)를 600 dpi 로 쓰려고 더했습니다. 첫 두 인자(path, rgb)는
          SPEC 8장 그대로입니다.
        - 받은 배열은 고치지 않습니다.

    예외
        ImageWriteError(ValueError)  모르는 확장자, numpy 배열이 아님, uint8 이 아님,
            모양이 (H, W, 3) 이 아님(회색조 2차원, 알파가 붙은 4채널 포함), 크기가 0,
            JPEG 품질이 1~100 밖, 그 형식으로 묶지 못하는 크기(JPEG 은 한 변 65535 px 까지),
            dpi 가 1 이상의 정수가 아님(bool·실수 포함), TIFF 가 아닌 형식에 dpi.
        OSError  폴더를 만들지 못하거나 파일을 쓰지 못할 때(권한, 디스크 공간 등).
    """
    p = _path_str(path, "저장할 영상")
    ext = os.path.splitext(p)[1].lower()
    if ext not in _WRITE_EXTENSIONS:
        raise ImageWriteError(
            f"모르는 확장자입니다({ext or '확장자 없음'}). "
            f".png, .tif, .tiff, .jpg, .jpeg, .bmp 중 하나로 주십시오: {p}")
    if not isinstance(rgb, np.ndarray):
        raise ImageWriteError(
            f"저장할 영상은 numpy 배열이어야 합니다(받은 것: {type(rgb).__name__}).")
    if rgb.dtype != np.uint8:
        raise ImageWriteError(
            f"저장할 영상의 자료형은 uint8 이어야 합니다(받은 것: {rgb.dtype}).")
    if rgb.ndim != 3 or rgb.shape[2] != 3:
        raise ImageWriteError(
            f"저장할 영상의 모양은 (높이, 너비, 3) 이어야 합니다(받은 것: {rgb.shape}).")
    if rgb.shape[0] == 0 or rgb.shape[1] == 0:
        raise ImageWriteError(f"크기가 0 인 영상은 저장할 수 없습니다(받은 것: {rgb.shape}).")
    if isinstance(jpeg_quality, bool) or not isinstance(jpeg_quality, (int, np.integer)) \
            or not 1 <= int(jpeg_quality) <= 100:
        raise ImageWriteError(f"JPEG 품질은 1~100 의 정수여야 합니다(받은 것: {jpeg_quality!r}).")
    if os.path.isdir(p):
        raise ImageWriteError(f"같은 이름의 폴더가 있어 저장할 수 없습니다: {p}")

    cv_ext = _WRITE_EXTENSIONS[ext]
    dpi = _check_write_dpi(dpi, cv_ext)
    bgr = cv2.cvtColor(np.ascontiguousarray(rgb), cv2.COLOR_RGB2BGR)
    try:
        ok, encoded = cv2.imencode(cv_ext, bgr, _encode_params(cv_ext, jpeg_quality, dpi))
    except cv2.error as e:
        raise ImageWriteError(
            f"영상을 {ext} 형식으로 묶지 못했습니다(크기 {rgb.shape[1]} x {rgb.shape[0]}): "
            f"{str(e).strip().splitlines()[-1]}") from None
    del bgr
    if not ok:
        raise ImageWriteError(
            f"영상을 {ext} 형식으로 묶지 못했습니다(크기 {rgb.shape[1]} x {rgb.shape[0]}).")

    parent = os.path.dirname(p)
    if parent:
        os.makedirs(parent, exist_ok=True)
    tmp = f"{p}.{os.getpid()}.part"
    try:
        with open(tmp, "wb") as f:
            f.write(memoryview(np.ascontiguousarray(encoded).reshape(-1)))
        os.replace(tmp, p)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise
