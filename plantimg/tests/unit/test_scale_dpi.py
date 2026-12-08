"""read_dpi / read_resolution: 파일에 적힌 해상도 읽기(PNG pHYs, TIFF 태그, JPEG JFIF, BMP).

기대값은 파일에 적어 넣은 숫자와 단위 환산의 정의에서 옵니다.
    PNG·BMP: dpi = (미터당 픽셀 수) x 0.0254
    TIFF: 인치 단위는 그대로, cm 단위는 x 2.54
    JPEG(JFIF): 인치당은 그대로, cm당은 x 2.54, 단위 없음은 None
시험 파일은 struct·zlib 로 직접 조립하거나 Pillow·tifffile·cv2(다른 라이브러리)로 씁니다.
"""

import io
import struct
import zlib

import cv2
import numpy as np
import pytest
import tifffile
from PIL import Image

from plantimg.io import ImageNotFoundError, ImageReadError, read_image
from plantimg.scale import (
    NonSquarePixelError,
    mm_per_px_from_dpi,
    read_dpi,
    read_resolution,
)

KOREAN_DIR = "한글 폴더 (1)"
KOREAN_STEM = "현미 600dpi (2)"


@pytest.fixture
def kdir(tmp_path):
    d = tmp_path / KOREAN_DIR
    d.mkdir()
    return d


# ---------------------------------------------------------------------------
# 시험 파일 조립
# ---------------------------------------------------------------------------

def _png_chunk(ctype, data):
    return struct.pack(">I", len(data)) + ctype + data + struct.pack(">I", zlib.crc32(ctype + data) & 0xFFFFFFFF)


def make_png(extra_chunks=()):
    """4 x 3 RGB PNG. extra_chunks 는 IDAT 앞에 넣는 (이름, 내용) 목록입니다."""
    w, h = 4, 3
    raw = b"".join(b"\x00" + bytes(range(y, y + w * 3)) for y in range(h))
    out = b"\x89PNG\r\n\x1a\n" + _png_chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
    for ctype, data in extra_chunks:
        out += _png_chunk(ctype, data)
    return out + _png_chunk(b"IDAT", zlib.compress(raw)) + _png_chunk(b"IEND", b"")


def phys(x, y, unit):
    return (b"pHYs", struct.pack(">IIB", x, y, unit))


PIXELS = np.arange(12, dtype=np.uint8).reshape(3, 4)


def make_tiff(extra_tags=None, byteorder="<"):
    """회색조 8비트 무압축 TIFF(3 x 4)를 struct 만으로 조립합니다.

    extra_tags: {태그 번호: (자료형 번호, 값)}. 자료형 2(글자)는 bytes, 3(SHORT)·4(LONG)은 정수 목록,
    5(분수)는 (분자, 분모) 목록입니다.
    """
    bo = byteorder
    data = PIXELS.tobytes()
    h, w = PIXELS.shape
    tags = {
        256: (4, [w]), 257: (4, [h]), 258: (3, [8]), 259: (3, [1]), 262: (3, [1]),
        273: (4, [8]), 277: (3, [1]), 278: (4, [h]), 279: (4, [len(data)]),
    }
    tags.update(extra_tags or {})
    entries = sorted(tags.items())
    ifd_offset = 8 + len(data)
    extra_offset = ifd_offset + 2 + 12 * len(entries) + 4
    extra = b""
    body = b""
    for tag, (typ, values) in entries:
        if typ == 2:
            raw, count = values, len(values)
        elif typ == 3:
            raw, count = struct.pack(bo + "H" * len(values), *values), len(values)
        elif typ == 4:
            raw, count = struct.pack(bo + "I" * len(values), *values), len(values)
        elif typ == 5:
            raw, count = b"".join(struct.pack(bo + "II", n, d) for n, d in values), len(values)
        else:
            raise ValueError(typ)
        if len(raw) <= 4:
            field = raw.ljust(4, b"\x00")
        else:
            field = struct.pack(bo + "I", extra_offset + len(extra))
            extra += raw + (b"\x00" if len(raw) % 2 else b"")
        body += struct.pack(bo + "HHI", tag, typ, count) + field
    head = (b"II" if bo == "<" else b"MM") + struct.pack(bo + "HI", 42, ifd_offset)
    return head + data + struct.pack(bo + "H", len(entries)) + body + struct.pack(bo + "I", 0) + extra


def res_tags(x, y, unit=None):
    """해상도 태그 묶음. x, y 는 (분자, 분모) 또는 None, unit 은 1(없음)·2(인치)·3(cm) 또는 None(태그 없음)."""
    tags = {}
    if x is not None:
        tags[282] = (5, [x])
    if y is not None:
        tags[283] = (5, [y])
    if unit is not None:
        tags[296] = (3, [unit])
    return tags


def _write(path, data):
    path.write_bytes(data)
    return path


def _jpeg_bytes(**kwargs):
    buf = io.BytesIO()
    Image.new("RGB", (16, 12), (120, 90, 60)).save(buf, format="JPEG", **kwargs)
    data = buf.getvalue()
    # Pillow 는 SOI 바로 뒤에 JFIF APP0 을 씁니다(아래 위치 계산의 전제).
    assert data[:4] == b"\xff\xd8\xff\xe0" and data[6:11] == b"JFIF\x00"
    return data


def _patch_jfif(data, units, xd, yd):
    """JFIF 머리의 단위(13번째 바이트)와 밀도(14~17)를 고칩니다."""
    return data[:13] + struct.pack(">BHH", units, xd, yd) + data[18:]


def _strip_jfif(data):
    """JFIF APP0 구획을 통째로 뺍니다."""
    (seg_len,) = struct.unpack(">H", data[4:6])
    return data[:2] + data[4 + seg_len:]


# ---------------------------------------------------------------------------
# 조립한 시험 파일이 정상 파일인지(다른 라이브러리로 확인)
# ---------------------------------------------------------------------------

def test_handmade_files_are_valid(kdir):
    png = _write(kdir / "조립 PNG.png", make_png([phys(23622, 23622, 1)]))
    with Image.open(png) as im:
        assert im.size == (4, 3) and im.mode == "RGB"
    for bo in ("<", ">"):
        tif = _write(kdir / f"조립 TIFF {'LE' if bo == '<' else 'BE'}.tif",
                     make_tiff(res_tags((600, 1), (600, 1), 2), byteorder=bo))
        assert np.array_equal(tifffile.imread(tif), PIXELS)
        with Image.open(tif) as im:
            assert np.array_equal(np.asarray(im), PIXELS)
        assert np.array_equal(read_image(tif)[..., 0], PIXELS)


# ---------------------------------------------------------------------------
# PNG
# ---------------------------------------------------------------------------

def test_png_phys_600dpi_on_korean_path(kdir):
    path = _write(kdir / (KOREAN_STEM + ".png"), make_png([phys(23622, 23622, 1)]))
    dpi = read_dpi(path)
    # 23622 px/m x 0.0254 = 599.9988 (PNG 는 미터당 픽셀 수를 정수로 적습니다)
    assert dpi == pytest.approx((599.9988, 599.9988), abs=1e-9)
    assert dpi[0] == pytest.approx(600, abs=0.01)
    assert mm_per_px_from_dpi(dpi) == pytest.approx(25.4 / 600, rel=1e-5)
    assert mm_per_px_from_dpi(dpi) == pytest.approx(0.04233, abs=1e-5)


def test_png_written_by_pillow(kdir):
    path = kdir / (KOREAN_STEM + " Pillow.png")
    Image.new("RGB", (8, 6)).save(path, dpi=(300, 300))
    dpi = read_dpi(path)
    assert dpi == pytest.approx((300, 300), abs=0.01)
    assert isinstance(dpi, tuple) and all(isinstance(v, float) for v in dpi)


def test_png_resolution_details(kdir):
    path = _write(kdir / "자세히.png", make_png([phys(47244, 47244, 1)]))
    info = read_resolution(path)
    assert info["format"] == "PNG"
    assert info["raw"] == (47244, 47244)
    assert info["raw_unit"] == "px/m"
    assert info["dpi"] == pytest.approx((47244 * 0.0254, 47244 * 0.0254), rel=1e-12)   # 1199.9976
    assert info["source"] != ""


def test_png_without_phys_returns_none(kdir):
    path = _write(kdir / "해상도 없음.png", make_png())
    assert read_dpi(path) is None
    info = read_resolution(path)
    assert info["dpi"] is None and info["raw"] is None and info["note"] != ""


def test_png_phys_without_unit_returns_none(kdir):
    """단위 0 은 가로·세로 비율만 뜻합니다."""
    path = _write(kdir / "비율만.png", make_png([phys(3, 2, 0)]))
    assert read_dpi(path) is None
    info = read_resolution(path)
    assert info["raw"] == (3, 2)


def test_png_phys_zero_returns_none(kdir):
    path = _write(kdir / "0.png", make_png([phys(0, 0, 1)]))
    assert read_dpi(path) is None


def test_png_different_x_and_y_are_returned_as_written(kdir):
    path = _write(kdir / "가로세로 다름.png", make_png([phys(11811, 23622, 1)]))
    dpi = read_dpi(path)
    assert dpi == pytest.approx((11811 * 0.0254, 23622 * 0.0254), rel=1e-12)   # 299.9994, 599.9988
    with pytest.raises(NonSquarePixelError):
        mm_per_px_from_dpi(dpi)


def test_png_dpi_is_read_without_pixel_data(kdir):
    """머리만 읽으므로 픽셀 자료가 잘린 파일에서도 dpi 는 읽힙니다(큰 파일에서 빠른 이유)."""
    data = make_png([phys(23622, 23622, 1)])
    cut = data[: data.index(b"IDAT") + 6]
    path = _write(kdir / "머리만.png", cut)
    assert read_dpi(path) == pytest.approx((599.9988, 599.9988), abs=1e-9)


# ---------------------------------------------------------------------------
# TIFF
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("byteorder", ["<", ">"])
def test_tiff_inch(kdir, byteorder):
    path = _write(kdir / (KOREAN_STEM + ".tif"), make_tiff(res_tags((600, 1), (600, 1), 2), byteorder))
    assert read_dpi(path) == (600.0, 600.0)
    assert mm_per_px_from_dpi(read_dpi(path)) == pytest.approx(0.0423333, abs=1e-7)


def test_tiff_inch_fraction(kdir):
    path = _write(kdir / "분수.tif", make_tiff(res_tags((1200, 2), (3000000, 10000), 2)))
    assert read_dpi(path) == (600.0, 300.0)


@pytest.mark.parametrize("byteorder", ["<", ">"])
def test_tiff_centimeter(kdir, byteorder):
    """cm당 236.2205 px = 인치당 236.2205 x 2.54 = 600.00007 px."""
    path = _write(kdir / (KOREAN_STEM + " cm.tif"),
                  make_tiff(res_tags((2362205, 10000), (2362205, 10000), 3), byteorder))
    dpi = read_dpi(path)
    assert dpi == pytest.approx((600.00007, 600.00007), abs=1e-6)
    info = read_resolution(path)
    assert info["raw"] == pytest.approx((236.2205, 236.2205), rel=1e-12)
    assert info["raw_unit"] == "px/cm"


def test_tiff_centimeter_simple(kdir):
    path = _write(kdir / "cm 100.tif", make_tiff(res_tags((100, 1), (100, 1), 3)))
    assert read_dpi(path) == pytest.approx((254.0, 254.0), rel=1e-12)


def test_tiff_unit_none_returns_none(kdir):
    path = _write(kdir / "단위 없음.tif", make_tiff(res_tags((600, 1), (600, 1), 1)))
    assert read_dpi(path) is None
    info = read_resolution(path)
    assert info["raw"] == (600.0, 600.0) and info["raw_unit"] == "단위 없음"


def test_tiff_without_resolution_tags_returns_none(kdir):
    path = _write(kdir / "해상도 없음.tif", make_tiff())
    assert read_dpi(path) is None


def test_tiff_missing_unit_tag_means_inch(kdir):
    """정한 동작: 단위 태그가 없으면 TIFF 6.0 규격의 기본값(인치)으로 읽고, 그 사실을 note 에 적습니다."""
    path = _write(kdir / "단위 태그 없음.tif", make_tiff(res_tags((300, 1), (300, 1), None)))
    assert read_dpi(path) == (300.0, 300.0)
    assert read_resolution(path)["note"] != ""


@pytest.mark.parametrize("x, y", [((600, 0), (600, 1)), ((0, 1), (600, 1)), ((600, 1), None), (None, (600, 1))])
def test_tiff_invalid_or_partial_resolution_returns_none(kdir, x, y):
    path = _write(kdir / "잘못된 해상도.tif", make_tiff(res_tags(x, y, 2)))
    assert read_dpi(path) is None


def test_tiff_resolution_stored_as_integer_type(kdir):
    tags = {282: (4, [600]), 283: (4, [600]), 296: (3, [2])}
    path = _write(kdir / "정수형.tif", make_tiff(tags))
    assert read_dpi(path) == (600.0, 600.0)


def test_tiff_different_x_and_y_are_returned_as_written(kdir):
    path = _write(kdir / "가로세로 다름.tif", make_tiff(res_tags((600, 1), (300, 1), 2)))
    assert read_dpi(path) == (600.0, 300.0)
    with pytest.raises(NonSquarePixelError):
        mm_per_px_from_dpi(read_dpi(path))


def test_tiff_written_by_pillow_inch_and_cm(kdir):
    im = Image.new("RGB", (8, 6))
    inch = kdir / "Pillow 인치.tif"
    im.save(inch, dpi=(1200, 1200))
    assert read_dpi(inch) == pytest.approx((1200, 1200), rel=1e-9)
    cm = kdir / "Pillow cm.tif"
    im.save(cm, resolution=100.0, resolution_unit=3)
    assert read_dpi(cm) == pytest.approx((254, 254), rel=1e-6)


@pytest.mark.parametrize("bigtiff", [False, True])
@pytest.mark.parametrize("byteorder", ["<", ">"])
def test_tiff_written_by_tifffile(kdir, bigtiff, byteorder):
    a = np.zeros((6, 8, 3), np.uint8)
    inch = kdir / "tifffile 인치.tif"
    tifffile.imwrite(inch, a, photometric="rgb", resolution=(600, 600), resolutionunit="INCH",
                     bigtiff=bigtiff, byteorder=byteorder)
    assert read_dpi(inch) == (600.0, 600.0)
    cm = kdir / "tifffile cm.tif"
    tifffile.imwrite(cm, a, photometric="rgb", resolution=((1000, 1), (1000, 1)),
                     resolutionunit="CENTIMETER", bigtiff=bigtiff, byteorder=byteorder)
    assert read_dpi(cm) == pytest.approx((2540, 2540), rel=1e-12)
    none = kdir / "tifffile 기본.tif"
    tifffile.imwrite(none, a, photometric="rgb", bigtiff=bigtiff, byteorder=byteorder)
    assert read_dpi(none) is None       # tifffile 기본값은 1/1, 단위 없음


def test_tiff_written_by_cv2(kdir):
    ok, enc = cv2.imencode(".tif", np.zeros((6, 8, 3), np.uint8),
                           [cv2.IMWRITE_TIFF_XDPI, 300, cv2.IMWRITE_TIFF_YDPI, 300])
    assert ok
    path = _write(kdir / "cv2 300.tif", enc.tobytes())
    assert read_dpi(path) == pytest.approx((300, 300), rel=1e-9)


# --- ImageJ 가 저장한 TIFF (ij/io/TiffEncoder.java, ij/io/FileSaver.java 의 저장 방식대로 조립) ---

def imagej_tags(pixels_per_unit, unit_line, unit_tag=1):
    """ImageJ 의 writeScale 처럼 분모 1000000 의 분수로 적고, 단위 이름은 설명에 적습니다."""
    num = int(pixels_per_unit * 1000000.0)
    tags = res_tags((num, 1000000), (num, 1000000), unit_tag)
    description = b"ImageJ=1.54p\n" + unit_line + b"\n\x00"
    tags[270] = (2, description)
    return tags


def test_imagej_tiff_with_mm_scale(kdir):
    """ImageJ 에서 23.622047 px/mm(= 600 dpi)로 축척을 넣어 저장한 TIFF: 단위 태그 1 + 설명 unit=mm."""
    path = _write(kdir / "ImageJ 저장 (mm).tif", make_tiff(imagej_tags(23.622047, b"unit=mm")))
    dpi = read_dpi(path)
    assert dpi == pytest.approx((23.622047 * 25.4, 23.622047 * 25.4), rel=1e-9)   # 599.99999
    assert dpi[0] == pytest.approx(600, abs=1e-4)
    info = read_resolution(path)
    assert info["raw_unit"] == "px/mm"
    assert "ImageJ" in info["source"]


def test_imagej_tiff_with_micrometer_scale(kdir):
    """µm 는 ImageJ 가 \\u00B5m 로 적습니다. 2 px/µm = 2000 px/mm = 50800 px/inch."""
    path = _write(kdir / "ImageJ 저장 (µm).tif", make_tiff(imagej_tags(2.0, b"unit=\\u00B5m")))
    assert read_dpi(path) == pytest.approx((50800, 50800), rel=1e-9)
    path = _write(kdir / "ImageJ 저장 (um).tif", make_tiff(imagej_tags(2.0, b"unit=um")))
    assert read_dpi(path) == pytest.approx((50800, 50800), rel=1e-9)


def test_imagej_tiff_with_inch_and_cm_uses_the_tag_unit(kdir):
    path = _write(kdir / "ImageJ 저장 (inch).tif", make_tiff(imagej_tags(600.0, b"unit=inch", unit_tag=2)))
    assert read_dpi(path) == pytest.approx((600, 600), rel=1e-9)
    path = _write(kdir / "ImageJ 저장 (cm).tif", make_tiff(imagej_tags(100.0, b"unit=cm", unit_tag=3)))
    assert read_dpi(path) == pytest.approx((254, 254), rel=1e-9)


@pytest.mark.parametrize("unit_line", [b"unit=pixel", b"unit=furlong", b"images=1", b"unit=mm\nyunit=cm"])
def test_imagej_tiff_with_unusable_unit_returns_none(kdir, unit_line):
    path = _write(kdir / "ImageJ 저장 (모르는 단위).tif", make_tiff(imagej_tags(10.0, unit_line)))
    assert read_dpi(path) is None


def test_description_not_from_imagej_is_ignored(kdir):
    tags = res_tags((600, 1), (600, 1), 1)
    tags[270] = (2, b"scanned by something\nunit=mm\n\x00")
    path = _write(kdir / "다른 프로그램 설명.tif", make_tiff(tags))
    assert read_dpi(path) is None


# ---------------------------------------------------------------------------
# JPEG
# ---------------------------------------------------------------------------

def test_jpeg_jfif_dpi_on_korean_path(kdir):
    path = _write(kdir / (KOREAN_STEM + ".jpg"), _jpeg_bytes(dpi=(300, 300)))
    assert read_dpi(path) == (300.0, 300.0)
    info = read_resolution(path)
    assert info["raw"] == (300, 300) and info["raw_unit"] == "px/inch"


def test_jpeg_jfif_different_x_and_y(kdir):
    path = _write(kdir / "가로세로 다름.jpg", _patch_jfif(_jpeg_bytes(), 1, 300, 600))
    assert read_dpi(path) == (300.0, 600.0)


def test_jpeg_jfif_dots_per_cm(kdir):
    """단위 2(cm당): 118 px/cm x 2.54 = 299.72 px/inch."""
    path = _write(kdir / "cm당.jpg", _patch_jfif(_jpeg_bytes(), 2, 118, 118))
    assert read_dpi(path) == pytest.approx((299.72, 299.72), abs=1e-9)
    assert read_resolution(path)["raw_unit"] == "px/cm"


def test_jpeg_jfif_without_unit_returns_none(kdir):
    """단위 0 은 가로·세로 비율만 뜻합니다."""
    path = _write(kdir / "단위 없음.jpg", _patch_jfif(_jpeg_bytes(), 0, 300, 300))
    assert read_dpi(path) is None
    assert read_resolution(path)["raw"] == (300, 300)


def test_jpeg_default_from_pillow_has_no_dpi(kdir):
    path = _write(kdir / "Pillow 기본.jpg", _jpeg_bytes())
    assert read_dpi(path) is None


def test_jpeg_jfif_zero_density_returns_none(kdir):
    path = _write(kdir / "밀도 0.jpg", _patch_jfif(_jpeg_bytes(), 1, 0, 0))
    assert read_dpi(path) is None


def test_jpeg_without_jfif_returns_none_and_reports_exif_separately(kdir):
    """JFIF 가 없고 EXIF 에만 72 dpi 가 적힌 사진(카메라): dpi 는 None, EXIF 값은 참고로만 돌려줍니다."""
    exif = Image.Exif()
    exif[0x011A] = 72.0     # XResolution
    exif[0x011B] = 72.0     # YResolution
    exif[0x0128] = 2        # ResolutionUnit = 인치
    data = _strip_jfif(_jpeg_bytes(exif=exif))
    assert b"JFIF" not in data[:64] and b"Exif" in data[:64]
    path = _write(kdir / "카메라 사진 (EXIF 만).jpg", data)
    assert read_image(path).shape == (12, 16, 3)        # JFIF 를 빼도 정상 JPEG 입니다.
    assert read_dpi(path) is None
    info = read_resolution(path)
    assert info["exif_dpi"] == pytest.approx((72.0, 72.0))
    assert info["dpi"] is None


def test_jpeg_without_jfif_and_without_exif_returns_none(kdir):
    path = _write(kdir / "아무 정보 없음.jpg", _strip_jfif(_jpeg_bytes()))
    assert read_dpi(path) is None
    assert read_resolution(path)["exif_dpi"] is None


# ---------------------------------------------------------------------------
# BMP
# ---------------------------------------------------------------------------

def test_bmp_resolution(kdir):
    path = kdir / (KOREAN_STEM + ".bmp")
    Image.new("RGB", (8, 6)).save(path, dpi=(300, 300))
    x_ppm, y_ppm = struct.unpack("<ii", path.read_bytes()[38:46])
    assert x_ppm > 0 and y_ppm > 0
    dpi = read_dpi(path)
    assert dpi == pytest.approx((x_ppm * 0.0254, y_ppm * 0.0254), rel=1e-12)
    assert dpi == pytest.approx((300, 300), abs=0.02)


def test_bmp_zero_resolution_returns_none(kdir):
    buf = io.BytesIO()
    Image.new("RGB", (8, 6)).save(buf, format="BMP")
    data = buf.getvalue()
    patched = data[:38] + struct.pack("<ii", 0, 0) + data[46:]
    path = _write(kdir / "해상도 0.bmp", patched)
    assert read_dpi(path) is None


# ---------------------------------------------------------------------------
# 읽지 못하는 파일
# ---------------------------------------------------------------------------

def test_missing_file_raises(kdir):
    with pytest.raises(FileNotFoundError) as excinfo:
        read_dpi(kdir / "없는 파일.tif")
    assert isinstance(excinfo.value, ImageNotFoundError)


def test_non_image_empty_and_folder_raise(kdir):
    text = _write(kdir / "글.png", "영상이 아닙니다".encode("utf-8"))
    with pytest.raises(ImageReadError):
        read_dpi(text)
    empty = _write(kdir / "빈 파일.tif", b"")
    with pytest.raises(ImageReadError):
        read_dpi(empty)
    with pytest.raises(ImageReadError):
        read_dpi(kdir)


def test_broken_tiff_header_raises(kdir):
    path = _write(kdir / "깨진.tif", b"II*\x00" + struct.pack("<I", 5000) + b"\x00" * 20)
    with pytest.raises(ImageReadError):
        read_dpi(path)


def test_str_path_works(kdir):
    path = _write(kdir / (KOREAN_STEM + " 문자열.png"), make_png([phys(11811, 11811, 1)]))
    assert read_dpi(str(path)) == pytest.approx((299.9994, 299.9994), abs=1e-9)
