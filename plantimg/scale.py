"""축척(mm/px) 구하기입니다(docs/SPEC.md 10장).

세 가지 방법이 있습니다.
    1) 평판 스캐너: 파일에 적힌 dpi 를 읽어(read_dpi) mm/px = 25.4 / dpi (mm_per_px_from_dpi).
    2) 카메라·현미경: 영상 속 자 위의 두 점과 그 사이의 실제 길이(mm_per_px_from_points).
       ImageJ 의 Analyze > Set Scale 과 같은 계산입니다.
    3) 크기를 아는 기준 물체의 픽셀 수와 실제 넓이(mm_per_px_from_reference_area).

여기의 함수는 값을 계산해 돌려주기만 합니다. 파일에서 읽은 dpi 는 화면에 보여 주고 사용자가
확인한 뒤에 씁니다(SPEC 10장). 프로그램이 기본값으로 적어 넣는 72·96 dpi 같은 값이
실제 축척과 무관하게 들어 있는 파일이 많기 때문입니다.

가로·세로 해상도가 다른 파일
    read_dpi 는 두 값을 적힌 그대로 (가로, 세로) 로 돌려줍니다. mm_per_px_from_dpi 는 두 값이
    다르면 평균을 내지 않고 NonSquarePixelError 를 냅니다. 이 프로그램의 형태 계측
    (measure_objects 의 mm_per_px 하나)은 정사각형 픽셀을 전제로 하기 때문입니다.
"""

from __future__ import annotations

import math
import os
import re
import struct
from io import BytesIO

from .io import (
    ImageNotFoundError,
    ImageReadError,
    _jpeg_scan,
    _path_str,
    _png_scan,
    _sniff_format,
    _tiff_scan,
)

__all__ = [
    "read_dpi",
    "read_resolution",
    "mm_per_px_from_dpi",
    "mm_per_px_from_points",
    "mm_per_px_from_reference_area",
    "ScaleError",
    "NonSquarePixelError",
    "MM_PER_INCH",
]

MM_PER_INCH = 25.4
_INCH_PER_METER_PIXEL = 0.0254   # 미터당 픽셀 수 x 0.0254 = 인치당 픽셀 수
_CM_PER_INCH = 2.54

# 가로·세로 dpi 를 같다고 보는 상대 허용차입니다. 분수·실수 표현에서 생기는 끝자리 차이만 받아 줍니다.
DPI_EQUAL_REL_TOL = 1e-6


class ScaleError(ValueError):
    """축척 계산에 쓸 수 없는 입력(0, 음수, 숫자가 아닌 값, 같은 두 점 등)일 때 내는 예외입니다."""


class NonSquarePixelError(ScaleError):
    """가로와 세로 해상도가 달라 축척을 하나로 정할 수 없을 때 내는 예외입니다."""


# ---------------------------------------------------------------------------
# 파일에 적힌 해상도 읽기
# ---------------------------------------------------------------------------

def _result(fmt, dpi=None, source="", raw=None, raw_unit=None, note="", exif_dpi=None):
    return {
        "dpi": dpi,
        "format": fmt,
        "source": source,
        "raw": raw,
        "raw_unit": raw_unit,
        "note": note,
        "exif_dpi": exif_dpi,
    }


def _png_resolution(fp):
    scan = _png_scan(fp, stop_at_idat=True)
    phys = scan["phys"]
    if phys is None:
        return _result("PNG", note="PNG 에 해상도 정보(pHYs 청크)가 없습니다.")
    x, y, unit = phys
    if unit != 1:
        return _result("PNG", source="PNG pHYs 청크", raw=(x, y), raw_unit="단위 없음",
                       note="PNG 에 단위 없이 가로·세로 비율만 적혀 있어 dpi 를 알 수 없습니다.")
    if x <= 0 or y <= 0:
        return _result("PNG", source="PNG pHYs 청크", raw=(x, y), raw_unit="px/m",
                       note="PNG 에 적힌 해상도가 0 입니다.")
    dpi = (x * _INCH_PER_METER_PIXEL, y * _INCH_PER_METER_PIXEL)
    return _result("PNG", dpi=dpi, source="PNG pHYs 청크", raw=(x, y), raw_unit="px/m",
                   note="PNG 는 미터당 픽셀 수를 정수로 적습니다. 그래서 600 dpi 로 스캔한 영상이 "
                        "599.9988 dpi 로 읽힙니다(23622 px/m).")


def _tiff_number(entry):
    """TIFF 태그 값 하나를 실수로 바꿉니다. 분모가 0 이거나 숫자가 아니면 None."""
    if not entry or not entry["values"]:
        return None
    v = entry["values"][0]
    if entry["type"] in (5, 10):
        num, den = v
        if den == 0:
            return None
        return num / den
    if isinstance(v, (int, float)):
        return float(v)
    return None


def _tiff_resolution_values(scan):
    """TIFF 태그에서 (가로 값, 세로 값, 단위 번호 또는 None) 을 꺼냅니다."""
    x = _tiff_number(scan["tags"].get(282))
    y = _tiff_number(scan["tags"].get(283))
    unit_entry = scan["tags"].get(296)
    unit = None
    if unit_entry and unit_entry["type"] in (1, 3, 4):
        unit = int(unit_entry["values"][0])
    return x, y, unit


def _valid_resolution(v):
    return v is not None and math.isfinite(v) and v > 0


# ImageJ 가 TIFF 설명에 적는 길이 단위 -> 그 단위 하나가 몇 mm 인지
_IMAGEJ_UNIT_MM = {
    "inch": 25.4, "in": 25.4,
    "cm": 10.0,
    "mm": 1.0,
    "um": 1e-3, "µm": 1e-3, "μm": 1e-3, "micron": 1e-3, "microns": 1e-3,
    "nm": 1e-6,
    "m": 1000.0,
}


def _imagej_description_units(description):
    """ImageJ 가 쓴 TIFF 설명에서 (unit, yunit) 을 꺼냅니다. ImageJ 설명이 아니면 (None, None).

    ImageJ 는 인치·cm 가 아닌 단위(mm 등)로 축척을 넣은 영상을 저장할 때 ResolutionUnit 을
    1(단위 없음)로 적고 단위 이름을 설명의 "unit=mm" 줄에 적습니다(ij/io/TiffEncoder.java 302~311줄,
    ij/io/FileSaver.java 735~736줄). 아스키가 아닌 글자는 \\uXXXX 로 적습니다(같은 파일 812~823줄).
    """
    if not description or not description.startswith(b"ImageJ"):
        return None, None
    text = description.split(b"\x00", 1)[0].decode("latin-1")
    found = {}
    for line in text.splitlines():
        for key in ("unit", "yunit"):
            if line.startswith(key + "=") and key not in found:
                value = line[len(key) + 1:].strip()
                value = re.sub(r"\\u([0-9a-fA-F]{4})", lambda m: chr(int(m.group(1), 16)), value)
                found[key] = value
    return found.get("unit"), found.get("yunit")


def _tiff_resolution(fp):
    try:
        scan = _tiff_scan(fp, {270, 282, 283, 296}, count_pages=False)
    except (ValueError, struct.error) as e:
        raise ImageReadError(f"TIFF 구조를 읽지 못했습니다. 파일이 깨진 것 같습니다({e}).") from None
    x, y, unit = _tiff_resolution_values(scan)
    source = "TIFF XResolution/YResolution 태그"
    if x is None and y is None:
        return _result("TIFF", note="TIFF 에 해상도 태그(XResolution, YResolution)가 없습니다.")
    raw = (x, y)
    if not (_valid_resolution(x) and _valid_resolution(y)):
        return _result("TIFF", source=source, raw=raw,
                       note="TIFF 의 가로·세로 해상도 중 하나가 없거나 0 입니다.")
    if unit == 2 or unit is None:
        note = "" if unit == 2 else ("TIFF 에 단위 태그(ResolutionUnit)가 없어 규격의 기본값인 인치로 "
                                     "읽었습니다. ImageJ 는 이런 파일을 축척이 없는 것으로 봅니다.")
        return _result("TIFF", dpi=(x, y), source=source, raw=raw, raw_unit="px/inch", note=note)
    if unit == 3:
        return _result("TIFF", dpi=(x * _CM_PER_INCH, y * _CM_PER_INCH), source=source, raw=raw,
                       raw_unit="px/cm")
    # 단위 없음(1) 또는 모르는 값: ImageJ 가 저장한 파일이면 설명의 단위를 봅니다.
    desc_entry = scan["tags"].get(270)
    description = desc_entry["values"][0] if desc_entry and desc_entry["type"] == 2 else None
    ij_unit, ij_yunit = _imagej_description_units(description)
    if ij_unit is not None:
        mm = _IMAGEJ_UNIT_MM.get(ij_unit)
        if ij_yunit is not None and ij_yunit != ij_unit:
            return _result("TIFF", source=source, raw=raw, raw_unit=f"px/{ij_unit}, px/{ij_yunit}",
                           note="ImageJ 가 저장한 TIFF 인데 가로와 세로의 길이 단위가 달라 dpi 로 바꾸지 않았습니다.")
        if mm is not None:
            return _result("TIFF", dpi=(x * MM_PER_INCH / mm, y * MM_PER_INCH / mm),
                           source=source + " + ImageJ 설명의 단위", raw=raw, raw_unit=f"px/{ij_unit}",
                           note=f"ImageJ 가 저장한 TIFF 입니다. 설명에 적힌 단위({ij_unit})로 환산했습니다.")
        return _result("TIFF", source=source, raw=raw, raw_unit=f"px/{ij_unit}",
                       note=f"ImageJ 가 저장한 TIFF 인데 길이 단위({ij_unit})를 mm 로 바꾸는 법을 몰라 "
                            "dpi 로 바꾸지 않았습니다.")
    return _result("TIFF", source=source, raw=raw, raw_unit="단위 없음",
                   note="TIFF 의 해상도에 단위가 없어(ResolutionUnit = 1) dpi 를 알 수 없습니다.")


def _jpeg_exif_dpi(exif_bytes):
    """JPEG 의 EXIF 에 적힌 해상도(참고용)를 (가로 dpi, 세로 dpi) 로 돌려줍니다. 없으면 None."""
    if not exif_bytes:
        return None
    try:
        scan = _tiff_scan(BytesIO(exif_bytes), {282, 283, 296}, count_pages=False)
    except (ValueError, struct.error):
        return None
    x, y, unit = _tiff_resolution_values(scan)
    if not (_valid_resolution(x) and _valid_resolution(y)):
        return None
    if unit == 2 or unit is None:
        return (x, y)
    if unit == 3:
        return (x * _CM_PER_INCH, y * _CM_PER_INCH)
    return None


def _jpeg_resolution(fp):
    scan = _jpeg_scan(fp)
    exif_dpi = _jpeg_exif_dpi(scan["exif"])
    exif_note = ""
    if exif_dpi is not None:
        exif_note = (f" EXIF 에는 {exif_dpi[0]:g} x {exif_dpi[1]:g} dpi 라고 적혀 있습니다. 카메라는 실제 "
                     "축척과 무관한 값(72 등)을 적는 일이 많아 이 값은 dpi 로 쓰지 않았습니다.")
    jfif = scan["jfif"]
    if jfif is None:
        return _result("JPEG", exif_dpi=exif_dpi,
                       note="JPEG 에 JFIF 밀도 정보가 없습니다." + exif_note)
    units, x, y = jfif
    source = "JPEG JFIF 밀도"
    if units == 0:
        return _result("JPEG", source=source, raw=(x, y), raw_unit="단위 없음", exif_dpi=exif_dpi,
                       note="JPEG 의 JFIF 밀도에 단위가 없어(가로·세로 비율만 있음) dpi 를 알 수 없습니다."
                            + exif_note)
    if units not in (1, 2) or x <= 0 or y <= 0:
        return _result("JPEG", source=source, raw=(x, y), exif_dpi=exif_dpi,
                       note="JPEG 의 JFIF 밀도 값이 0 이거나 단위 번호가 규격에 없는 값입니다." + exif_note)
    if units == 1:
        return _result("JPEG", dpi=(float(x), float(y)), source=source, raw=(x, y), raw_unit="px/inch",
                       exif_dpi=exif_dpi)
    return _result("JPEG", dpi=(x * _CM_PER_INCH, y * _CM_PER_INCH), source=source, raw=(x, y),
                   raw_unit="px/cm", exif_dpi=exif_dpi)


def _bmp_resolution(fp):
    fp.seek(0)
    head = fp.read(46)
    if len(head) < 18:
        raise ImageReadError("BMP 머리가 잘렸습니다.")
    (header_size,) = struct.unpack("<I", head[14:18])
    if header_size < 40 or len(head) < 46:
        return _result("BMP", note="이 BMP 머리에는 해상도 항목이 없습니다.")
    x, y = struct.unpack("<ii", head[38:46])
    if x <= 0 or y <= 0:
        return _result("BMP", source="BMP 머리", raw=(x, y), raw_unit="px/m",
                       note="BMP 에 적힌 해상도가 0 입니다(해상도 정보 없음).")
    return _result("BMP", dpi=(x * _INCH_PER_METER_PIXEL, y * _INCH_PER_METER_PIXEL),
                   source="BMP 머리", raw=(x, y), raw_unit="px/m",
                   note="BMP 는 미터당 픽셀 수를 정수로 적습니다. 600 dpi 는 599.9988 dpi 로 읽힙니다.")


def read_resolution(path):
    """파일에 적힌 해상도를 자세히 읽어 dict 로 돌려줍니다. 픽셀 자료는 읽지 않아 큰 파일에서도 빠릅니다.

    화면에 "파일에 이렇게 적혀 있습니다"를 보여 줄 때 씁니다. dpi 만 필요하면 read_dpi 를 쓰십시오.

    돌려주는 dict
        dpi        (가로 dpi, 세로 dpi) 실수 두 개. 절대 단위의 해상도가 없으면 None
        format     "PNG", "TIFF", "JPEG", "BMP"
        source     어디에서 읽었는지(예: "PNG pHYs 청크"). 정보가 없으면 ""
        raw        파일에 적힌 값 그대로 (가로, 세로). 없으면 None
        raw_unit   raw 의 단위("px/m", "px/inch", "px/cm", "px/mm", "단위 없음" 등)
        note       사람이 읽을 설명(없으면 "")
        exif_dpi   JPEG 의 EXIF 에 적힌 해상도(참고용, dpi 로 쓰지 않음). 없으면 None

    읽는 곳과 환산
        PNG   pHYs 청크. 단위가 미터일 때만 dpi = (미터당 픽셀 수) x 0.0254. 단위 없음이면 None.
        TIFF  XResolution(282)/YResolution(283)과 ResolutionUnit(296). 인치(2)는 그대로,
              cm(3)는 x 2.54. 단위 태그가 없으면 TIFF 규격의 기본값인 인치. 단위 없음(1)이면 None.
              다만 ImageJ 가 저장한 TIFF(설명이 "ImageJ=" 로 시작)는 단위 없음(1)이어도 설명의
              "unit=mm" 같은 줄을 보고 환산합니다(ImageJ 가 mm 축척을 그렇게 저장합니다).
        JPEG  JFIF 밀도. 단위가 인치당(1)이면 그대로, cm당(2)이면 x 2.54, 단위 없음(0)이면 None.
              JFIF 가 없으면 None 입니다. EXIF 의 해상도는 카메라가 형식적으로 적는 값(72 등)이
              많아 dpi 로 쓰지 않고 exif_dpi 에 참고로만 넣습니다.
        BMP   머리의 미터당 픽셀 수. 0 이면 None.

    예외
        ImageNotFoundError(FileNotFoundError)  파일이 없을 때
        ImageReadError  폴더, 빈 파일, 영상이 아닌 파일, 머리가 깨진 파일일 때
    """
    p = _path_str(path, "해상도를 읽을 영상")
    if os.path.isdir(p):
        raise ImageReadError(f"영상 파일이 아니라 폴더입니다: {p}")
    try:
        f = open(p, "rb")
    except FileNotFoundError:
        raise ImageNotFoundError(f"영상 파일을 찾을 수 없습니다: {p}") from None
    except OSError as e:
        raise ImageReadError(f"영상 파일을 열지 못했습니다: {p} ({e})") from e
    with f:
        head = f.read(32)
        if not head:
            raise ImageReadError(f"빈 파일입니다(0 바이트): {p}")
        fmt = _sniff_format(head)
        try:
            if fmt == "PNG":
                return _png_resolution(f)
            if fmt == "TIFF":
                return _tiff_resolution(f)
            if fmt == "JPEG":
                return _jpeg_resolution(f)
            if fmt == "BMP":
                return _bmp_resolution(f)
        except ImageReadError as e:
            raise ImageReadError(f"{e} 파일: {p}") from None
    raise ImageReadError(
        f"영상 파일이 아니거나 지원하지 않는 형식입니다(PNG, TIFF, JPEG, BMP 만 읽습니다): {p}")


def read_dpi(path):
    """파일에 적힌 해상도를 (가로 dpi, 세로 dpi) 로 돌려줍니다. 적혀 있지 않으면 None 입니다.

    한글·공백·괄호가 든 경로에서 동작합니다. PNG(pHYs), TIFF(해상도 태그, 인치와 cm),
    JPEG(JFIF 밀도), BMP 를 읽습니다. 환산 규칙과 None 이 되는 경우는 read_resolution 의 설명에 있습니다.

    알아 둘 점
        - 값을 반올림하거나 고치지 않습니다. PNG 와 BMP 는 미터당 픽셀 수를 정수로 적기 때문에
          600 dpi 영상이 599.9988 로 읽힙니다(mm/px 로는 0.0002 % 차이). 화면에는 반올림해 보여 주고,
          사용자가 확인하거나 고친 값을 축척에 쓰십시오.
        - 가로와 세로가 달라도 평균 내지 않고 두 값을 그대로 돌려줍니다.
          mm_per_px_from_dpi 에 넘기면 NonSquarePixelError 가 납니다.
        - 72·96 dpi 는 프로그램이 기본값으로 적는 경우가 많습니다(ImageJ 도 TIFF 의 72 dpi 는 축척이
          없는 것으로 봅니다. ij/io/TiffDecoder.java 482~487줄). 여기서는 적힌 대로 돌려줍니다.
        - ImageJ 는 JPEG·PNG 의 dpi 를 읽지 않습니다(TIFF 만 읽습니다).
    """
    return read_resolution(path)["dpi"]


# ---------------------------------------------------------------------------
# 축척 계산
# ---------------------------------------------------------------------------

def _positive_number(value, name):
    """0 보다 큰 유한한 실수인지 확인해 float 로 돌려줍니다. 아니면 ScaleError 를 냅니다."""
    if value is None or isinstance(value, (bool, str, bytes)):
        raise ScaleError(f"{name} 값은 0 보다 큰 숫자여야 합니다(받은 값: {value!r}).")
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ScaleError(f"{name} 값은 0 보다 큰 숫자여야 합니다(받은 값: {value!r}).") from None
    if not math.isfinite(number) or number <= 0:
        raise ScaleError(f"{name} 값은 0 보다 큰 유한한 숫자여야 합니다(받은 값: {value!r}).")
    return number


def _as_pair(value):
    """(a, b) 꼴이면 두 원소의 튜플을, 숫자 하나이면 None 을 돌려줍니다."""
    if isinstance(value, (str, bytes)) or value is None:
        return None
    try:
        n = len(value)
    except TypeError:
        return None
    if n != 2:
        raise ScaleError(f"값 두 개(가로, 세로)가 필요합니다(받은 값: {value!r}).")
    return value[0], value[1]


def mm_per_px_from_dpi(dpi):
    """dpi 에서 축척 mm/px = 25.4 / dpi 를 계산합니다(600 dpi 이면 0.042333…).

    dpi 는 숫자 하나 또는 read_dpi 가 돌려준 (가로 dpi, 세로 dpi) 입니다.
    가로와 세로가 다르면(상대 차이 1e-6 초과) 평균을 내지 않고 NonSquarePixelError 를 냅니다.
    0, 음수, 무한대, 숫자가 아닌 값, None(해상도 정보 없음)은 ScaleError 입니다.
    """
    if dpi is None:
        raise ScaleError(
            "해상도 정보가 없습니다(None). 파일에 dpi 가 적혀 있지 않으면 스캔 해상도를 직접 입력하거나 "
            "영상 속 자로 축척을 정해 주십시오.")
    pair = _as_pair(dpi)
    if pair is None:
        value = _positive_number(dpi, "dpi")
    else:
        x = _positive_number(pair[0], "가로 dpi")
        y = _positive_number(pair[1], "세로 dpi")
        if not math.isclose(x, y, rel_tol=DPI_EQUAL_REL_TOL, abs_tol=0.0):
            raise NonSquarePixelError(
                f"가로 해상도({x:g} dpi)와 세로 해상도({y:g} dpi)가 다릅니다. "
                f"가로 {MM_PER_INCH / x:.6g} mm/px, 세로 {MM_PER_INCH / y:.6g} mm/px 입니다. "
                "이 프로그램의 계측은 가로·세로 축척이 같다고 전제하므로 평균을 내지 않고 멈춥니다. "
                "가로·세로 같은 해상도로 다시 스캔하거나, 영상 속 자에 선을 그어 축척을 직접 정해 주십시오.")
        value = x
    return MM_PER_INCH / value


def _point(p, name):
    pair = None
    try:
        pair = _as_pair(p)
    except ScaleError:
        pair = None
    if pair is None:
        raise ScaleError(f"{name}은 (x, y) 좌표 두 개여야 합니다(받은 값: {p!r}).")
    coords = []
    for v in pair:
        if v is None or isinstance(v, (bool, str, bytes)):
            raise ScaleError(f"{name}의 좌표는 숫자여야 합니다(받은 값: {p!r}).")
        try:
            c = float(v)
        except (TypeError, ValueError):
            raise ScaleError(f"{name}의 좌표는 숫자여야 합니다(받은 값: {p!r}).") from None
        if not math.isfinite(c):
            raise ScaleError(f"{name}의 좌표는 유한한 숫자여야 합니다(받은 값: {p!r}).")
        coords.append(c)
    return coords[0], coords[1]


def mm_per_px_from_points(p1, p2, real_length_mm):
    """영상 위 두 점 p1, p2(각각 (x, y) 픽셀 좌표)와 그 사이의 실제 길이(mm)로 mm/px 를 계산합니다.

    mm/px = 실제 길이 / 두 점 사이의 픽셀 거리, 픽셀 거리 = sqrt((x2 - x1)² + (y2 - y1)²).
    ImageJ 의 Set Scale 과 같은 계산입니다(pixelWidth = known / measured, measured 는 선의 픽셀 길이.
    ij/plugin/filter/ScaleDialog.java 99줄, ij/gui/Line.java 440~442줄).
    좌표는 정수가 아니어도 됩니다. 두 점의 차이만 쓰므로 좌표의 기준점(픽셀 모서리·중심)은 상관없습니다.

    ImageJ 와의 차이: ImageJ 대화상자는 선의 길이를 소수 넷째 자리까지만 적어 두고 그 값으로 계산합니다
    (ij/util/Tools.java 209~222줄). 여기서는 반올림하지 않습니다. 500 px 선이면 상대 차이가 1e-7 이하입니다.

    같은 두 점(거리 0), 0 이하이거나 유한하지 않은 길이, 숫자가 아닌 좌표는 ScaleError 입니다.
    """
    x1, y1 = _point(p1, "첫째 점")
    x2, y2 = _point(p2, "둘째 점")
    length = _positive_number(real_length_mm, "실제 길이(mm)")
    dx = x2 - x1
    dy = y2 - y1
    measured = math.sqrt(dx * dx + dy * dy)
    if not math.isfinite(measured) or measured <= 0:
        raise ScaleError(
            f"두 점이 같아 축척을 정할 수 없습니다(받은 점: {p1!r}, {p2!r}). 자의 두 눈금을 따로 찍어 주십시오.")
    return length / measured


def mm_per_px_from_reference_area(pixel_count, real_area_mm2):
    """크기를 아는 기준 물체의 픽셀 수와 실제 넓이(mm²)로 mm/px 를 계산합니다.

    픽셀 하나의 넓이 = 실제 넓이 / 픽셀 수 이므로 mm/px = sqrt(실제 넓이 / 픽셀 수) 입니다.
    Easy Leaf Area 가 붉은 기준 사각형의 픽셀 수로 넓이를 환산하는 것과 같은 원리입니다(SPEC 10장).
    기준 물체의 가장자리 픽셀을 어떻게 나누었는지에 따라 픽셀 수가 달라지므로, 기준 물체는
    클수록(가장자리 픽셀의 비중이 작을수록) 좋습니다.

    0 이하이거나 유한하지 않은 픽셀 수·넓이, 숫자가 아닌 값은 ScaleError 입니다.
    """
    count = _positive_number(pixel_count, "기준 물체의 픽셀 수")
    area = _positive_number(real_area_mm2, "기준 물체의 실제 넓이(mm²)")
    return math.sqrt(area / count)
