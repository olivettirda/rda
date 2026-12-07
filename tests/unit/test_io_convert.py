"""read_image 의 변환 규칙: 회색조·팔레트·알파·16비트 입력과 방향 태그.

기대값은 규칙의 정의에서 옵니다(구현 출력에서 베끼지 않습니다).
- 회색조: R = G = B = 회색 값
- 16비트: v // 256
- 알파: 버리고 저장된 색 값 그대로
- 방향 태그: 적용하지 않음(파일에 저장된 픽셀 순서 그대로)
시험 파일은 Pillow·tifffile(다른 라이브러리)로 쓰거나, zlib·struct 만으로 바이트를 직접 조립합니다.
"""

import hashlib
import io
import struct
import warnings
import zlib

import numpy as np
import pytest
import tifffile
from PIL import Image

from plantimg.io import (
    ImageValueChangeWarning,
    read_image,
    read_image_with_info,
)

KOREAN_DIR = "한글 폴더 (1)"


@pytest.fixture
def kdir(tmp_path):
    d = tmp_path / KOREAN_DIR
    d.mkdir()
    return d


def _png_chunk(ctype, data):
    return struct.pack(">I", len(data)) + ctype + data + struct.pack(">I", zlib.crc32(ctype + data) & 0xFFFFFFFF)


def make_png(pixels, color_type, bit_depth, extra_chunks=(), trailing_chunks=()):
    """zlib 과 struct 만으로 PNG 를 조립합니다.

    pixels: (H, W) 또는 (H, W, C) 정수 배열. color_type: 0 회색조, 2 RGB, 4 회색조+알파, 6 RGBA.
    extra_chunks 는 IDAT 앞에, trailing_chunks 는 IDAT 뒤에 넣는 (이름, 내용) 목록입니다.
    """
    h, w = pixels.shape[:2]
    dtype = ">u2" if bit_depth == 16 else "u1"
    rows = pixels.reshape(h, -1).astype(dtype)
    raw = b"".join(b"\x00" + rows[y].tobytes() for y in range(h))   # 줄마다 필터 0(없음)
    out = b"\x89PNG\r\n\x1a\n"
    out += _png_chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, bit_depth, color_type, 0, 0, 0))
    for ctype, data in extra_chunks:
        out += _png_chunk(ctype, data)
    out += _png_chunk(b"IDAT", zlib.compress(raw))
    for ctype, data in trailing_chunks:
        out += _png_chunk(ctype, data)
    out += _png_chunk(b"IEND", b"")
    return out


def exif_with_orientation(value, byteorder="<"):
    """방향 태그(274) 하나만 든 EXIF(TIFF 구조) 바이트."""
    head = (b"II" if byteorder == "<" else b"MM") + struct.pack(byteorder + "HI", 42, 8)
    ifd = struct.pack(byteorder + "H", 1) + struct.pack(byteorder + "HHIHH", 274, 3, 1, value, 0)
    return head + ifd + struct.pack(byteorder + "I", 0)


def _no_warning_read(path):
    """경고가 하나도 나지 않아야 하는 읽기."""
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        return read_image(path)


def _rng(seed=0):
    return np.random.default_rng(seed)


# ---------------------------------------------------------------------------
# 회색조, 1비트, 팔레트 (값이 그대로인 변환)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("fmt, ext", [("PNG", ".png"), ("TIFF", ".tif"), ("BMP", ".bmp")])
def test_gray8_becomes_three_equal_channels(kdir, fmt, ext):
    gray = _rng(1).integers(0, 256, size=(23, 31), dtype=np.uint8)
    path = kdir / ("회색조 (8비트)" + ext)
    Image.fromarray(gray).save(path, format=fmt)
    out = _no_warning_read(path)
    assert out.shape == (23, 31, 3) and out.dtype == np.uint8
    for c in range(3):
        assert np.array_equal(out[..., c], gray)


def test_gray_jpeg_becomes_three_equal_channels(kdir):
    _y, x = np.mgrid[0:48, 0:64]
    gray = (x * 255 // 63).astype(np.uint8)      # 왼쪽 0 에서 오른쪽 255 까지 부드럽게
    path = kdir / "회색조 (JPEG).jpg"
    Image.fromarray(gray).save(path, format="JPEG", quality=95)
    out = _no_warning_read(path)
    assert out.shape == (48, 64, 3)
    assert np.array_equal(out[..., 0], out[..., 1]) and np.array_equal(out[..., 1], out[..., 2])
    assert np.abs(out[..., 0].astype(int) - gray).mean() < 2.0


def test_gray8_info_lists_conversion_without_value_change(kdir):
    path = kdir / "회색조 정보.png"
    Image.fromarray(np.full((5, 6), 77, np.uint8)).save(path)
    out, info = read_image_with_info(path)
    assert np.array_equal(out, np.full((5, 6, 3), 77, np.uint8))
    assert info["format"] == "PNG"
    assert info["source_channels"] == 1
    assert info["source_dtype"] == "uint8"
    assert info["height"] == 5 and info["width"] == 6
    assert len(info["conversions"]) == 1
    assert info["value_changes"] == []
    assert info["source_value_range"] is None


@pytest.mark.parametrize("fmt, ext", [("PNG", ".png"), ("TIFF", ".tif"), ("BMP", ".bmp")])
def test_one_bit_image_becomes_0_and_255(kdir, fmt, ext):
    bits = _rng(2).integers(0, 2, size=(9, 13)).astype(bool)
    path = kdir / ("흑백 1비트" + ext)
    Image.fromarray(bits).save(path, format=fmt)
    out = _no_warning_read(path)
    expected = np.where(bits, 255, 0).astype(np.uint8)
    for c in range(3):
        assert np.array_equal(out[..., c], expected)


@pytest.mark.parametrize("fmt, ext", [("PNG", ".png"), ("TIFF", ".tif"), ("BMP", ".bmp")])
def test_palette_image_becomes_palette_colours(kdir, fmt, ext):
    index = _rng(3).integers(0, 4, size=(10, 14), dtype=np.uint8)
    palette = np.array([[10, 20, 30], [200, 100, 50], [0, 255, 0], [255, 255, 255]], np.uint8)
    im = Image.fromarray(index, mode="P")
    im.putpalette(palette.tobytes())
    path = kdir / ("팔레트 (색 번호)" + ext)
    im.save(path, format=fmt)
    out = _no_warning_read(path)
    assert np.array_equal(out, palette[index])


def test_rgb8_png_built_by_hand_is_read_exactly(kdir):
    rgb = _rng(4).integers(0, 256, size=(7, 9, 3), dtype=np.uint8)
    path = kdir / "손으로 만든 RGB.png"
    path.write_bytes(make_png(rgb, color_type=2, bit_depth=8))
    out, info = read_image_with_info(path)
    assert np.array_equal(out, rgb)
    assert info["conversions"] == [] and info["value_changes"] == [] and info["notes"] == []
    assert info["source_channels"] == 3


def test_png_gamma_chunk_is_not_applied(kdir):
    """감마(gAMA)가 적혀 있어도 저장된 값 그대로 읽습니다."""
    rgb = _rng(5).integers(0, 256, size=(7, 9, 3), dtype=np.uint8)
    path = kdir / "감마 0.3.png"
    path.write_bytes(make_png(rgb, 2, 8, extra_chunks=[(b"gAMA", struct.pack(">I", 30000))]))
    assert np.array_equal(_no_warning_read(path), rgb)


# ---------------------------------------------------------------------------
# 알파(투명도)
# ---------------------------------------------------------------------------

def test_rgba_png_with_transparency_keeps_stored_rgb_and_warns(kdir):
    rgba = _rng(6).integers(0, 256, size=(8, 11, 4), dtype=np.uint8)
    rgba[0, 0, 3] = 0       # 완전히 투명한 픽셀
    rgba[0, 1, 3] = 128     # 반투명한 픽셀
    path = kdir / "투명 배경 (RGBA).png"
    path.write_bytes(make_png(rgba, color_type=6, bit_depth=8))
    with pytest.warns(ImageValueChangeWarning):
        out = read_image(path)
    assert out.shape == (8, 11, 3)
    assert np.array_equal(out, rgba[..., :3])       # 배경색에 섞지 않고 저장된 값 그대로
    _, info = read_image_with_info(path)
    assert info["source_channels"] == 4
    assert len(info["value_changes"]) == 1


def test_rgba_png_fully_opaque_reads_without_warning(kdir):
    rgba = _rng(7).integers(0, 256, size=(8, 11, 4), dtype=np.uint8)
    rgba[..., 3] = 255
    path = kdir / "불투명 (RGBA).png"
    path.write_bytes(make_png(rgba, color_type=6, bit_depth=8))
    out = _no_warning_read(path)
    assert np.array_equal(out, rgba[..., :3])
    _, info = read_image_with_info(path)
    assert info["value_changes"] == []
    assert len(info["conversions"]) == 1


def test_rgba_png_written_by_pillow(kdir):
    rgba = _rng(8).integers(0, 256, size=(6, 8, 4), dtype=np.uint8)
    path = kdir / "Pillow RGBA.png"
    Image.fromarray(rgba, mode="RGBA").save(path)
    with pytest.warns(ImageValueChangeWarning):
        out = read_image(path)
    assert np.array_equal(out, rgba[..., :3])


def test_gray_alpha_png_keeps_stored_gray(kdir):
    la = _rng(9).integers(0, 256, size=(6, 8, 2), dtype=np.uint8)
    la[0, 0, 1] = 10
    path = kdir / "회색조+알파.png"
    path.write_bytes(make_png(la, color_type=4, bit_depth=8))
    with pytest.warns(ImageValueChangeWarning):
        out = read_image(path)
    for c in range(3):
        assert np.array_equal(out[..., c], la[..., 0])


@pytest.mark.parametrize("extrasample", ["unassalpha", "assocalpha"])
@pytest.mark.parametrize("byteorder", ["<", ">"])
def test_rgba_tiff_keeps_stored_rgb(kdir, extrasample, byteorder):
    """TIFF 의 알파(결합·비결합 모두): 디코더가 색에 알파를 곱하지 않은, 저장된 값이어야 합니다."""
    rgba = _rng(10).integers(0, 256, size=(6, 8, 4), dtype=np.uint8)
    rgba[..., 3] = _rng(11).integers(0, 200, size=(6, 8), dtype=np.uint8)
    path = kdir / f"알파 TIFF ({extrasample}).tif"
    tifffile.imwrite(path, rgba, photometric="rgb", extrasamples=[extrasample], byteorder=byteorder)
    with pytest.warns(ImageValueChangeWarning):
        out = read_image(path)
    assert np.array_equal(out, rgba[..., :3])


# ---------------------------------------------------------------------------
# 16비트
# ---------------------------------------------------------------------------

BOUNDARY_16 = [0, 1, 255, 256, 257, 511, 512, 32767, 32768, 51200, 65279, 65280, 65535]
# v // 256 을 손으로 계산한 값입니다.
BOUNDARY_8 = [0, 0, 0, 1, 1, 1, 2, 127, 128, 200, 254, 255, 255]


def test_boundary_table_is_floor_division_by_256():
    assert [v // 256 for v in BOUNDARY_16] == BOUNDARY_8


def test_gray16_png_is_reduced_by_floor_division_256(kdir):
    g16 = np.tile(np.array(BOUNDARY_16, np.uint16), (3, 1))
    path = kdir / "회색조 16비트.png"
    path.write_bytes(make_png(g16, color_type=0, bit_depth=16))
    with pytest.warns(ImageValueChangeWarning):
        out = read_image(path)
    assert out.shape == (3, len(BOUNDARY_16), 3) and out.dtype == np.uint8
    for c in range(3):
        assert out[0, :, c].tolist() == BOUNDARY_8
    _, info = read_image_with_info(path)
    assert info["source_dtype"] == "uint16"
    assert info["source_value_range"] == (0, 65535)
    assert len(info["value_changes"]) == 1


@pytest.mark.parametrize("byteorder", ["<", ">"])
def test_gray16_tiff_is_reduced_by_floor_division_256(kdir, byteorder):
    g16 = np.tile(np.array(BOUNDARY_16, np.uint16), (4, 1))
    path = kdir / "회색조 16비트.tif"
    tifffile.imwrite(path, g16, byteorder=byteorder)
    with pytest.warns(ImageValueChangeWarning):
        out = read_image(path)
    for c in range(3):
        assert out[0, :, c].tolist() == BOUNDARY_8


def test_rgb16_png_is_reduced_by_floor_division_256(kdir):
    rgb16 = _rng(12).integers(0, 65536, size=(5, 7, 3), dtype=np.uint16)
    path = kdir / "RGB 48비트.png"
    path.write_bytes(make_png(rgb16, color_type=2, bit_depth=16))
    with pytest.warns(ImageValueChangeWarning):
        out = read_image(path)
    assert np.array_equal(out, (rgb16 // 256).astype(np.uint8))


def test_rgb16_tiff_is_reduced_by_floor_division_256(kdir):
    rgb16 = _rng(13).integers(0, 65536, size=(5, 7, 3), dtype=np.uint16)
    path = kdir / "RGB 48비트 (스캐너).tif"
    tifffile.imwrite(path, rgb16, photometric="rgb")
    with pytest.warns(ImageValueChangeWarning):
        out = read_image(path)
    assert np.array_equal(out, (rgb16 // 256).astype(np.uint8))
    _, info = read_image_with_info(path)
    assert info["source_value_range"] == (int(rgb16.min()), int(rgb16.max()))


def test_rgba16_png_drops_alpha_and_reduces(kdir):
    rgba16 = _rng(14).integers(0, 65536, size=(4, 6, 4), dtype=np.uint16)
    path = kdir / "RGBA 64비트.png"
    path.write_bytes(make_png(rgba16, color_type=6, bit_depth=16))
    with pytest.warns(ImageValueChangeWarning):
        out = read_image(path)
    assert np.array_equal(out, (rgba16[..., :3] // 256).astype(np.uint8))
    _, info = read_image_with_info(path)
    assert len(info["value_changes"]) == 2      # 16비트 축소 + 투명도 무시
    # 원본 값 범위는 알파를 뺀 색 채널에서 구합니다.
    assert info["source_value_range"] == (int(rgba16[..., :3].min()), int(rgba16[..., :3].max()))


def test_twelve_bit_data_in_16bit_file_reads_dark_and_says_so(kdir):
    """12비트 자료(최댓값 4095)는 규칙대로 0~15 로 읽히고, 그 사실이 info 에 남습니다."""
    g12 = np.array([[0, 1000, 2047, 4095]], np.uint16)
    path = kdir / "현미경 12비트.tif"
    tifffile.imwrite(path, g12)
    out, info = read_image_with_info(path)
    assert out[0, :, 0].tolist() == [0, 3, 7, 15]       # 1000//256=3, 2047//256=7, 4095//256=15
    assert info["source_value_range"] == (0, 4095)
    assert "4096" in info["value_changes"][0]


# ---------------------------------------------------------------------------
# 방향 태그: 적용하지 않습니다
# ---------------------------------------------------------------------------

def _marked_image():
    """왼쪽 위 빨강, 오른쪽 아래 파랑인 40 x 60 영상(돌리면 바로 드러납니다)."""
    a = np.full((40, 60, 3), 128, np.uint8)
    a[:12, :20] = (255, 0, 0)
    a[28:, 40:] = (0, 0, 255)
    return a


@pytest.mark.parametrize("orientation", [1, 3, 6, 8])
def test_jpeg_exif_orientation_is_not_applied(kdir, orientation):
    stored = _marked_image()
    exif = Image.Exif()
    exif[0x0112] = orientation
    path = kdir / f"휴대전화 사진 (방향 {orientation}).jpg"
    Image.fromarray(stored).save(path, format="JPEG", quality=95, subsampling=0, exif=exif)
    out, info = read_image_with_info(path)
    assert out.shape == (40, 60, 3)                         # 돌리지 않았으므로 저장된 크기 그대로
    assert np.abs(out.astype(int) - stored).mean() < 2.0    # 저장된 픽셀 순서 그대로
    r, g, b = out[:8, :16].reshape(-1, 3).mean(axis=0)
    assert r > 230 and g < 30 and b < 30                    # 왼쪽 위는 여전히 빨강
    assert info["orientation_tag"] == orientation
    assert (len(info["notes"]) == 1) == (orientation != 1)
    assert info["value_changes"] == []


def test_png_exif_orientation_is_not_applied(kdir):
    stored = _marked_image()
    for name, kwargs in (("앞", {"extra_chunks": [(b"eXIf", exif_with_orientation(6))]}),
                         ("뒤", {"trailing_chunks": [(b"eXIf", exif_with_orientation(6, ">"))]})):
        path = kdir / f"방향 6 (eXIf {name}).png"
        path.write_bytes(make_png(stored, 2, 8, **kwargs))
        out, info = read_image_with_info(path)
        assert np.array_equal(out, stored)
        assert info["orientation_tag"] == 6
        assert len(info["notes"]) == 1


@pytest.mark.parametrize("orientation", [1, 2, 3, 4, 5, 6, 7, 8])
@pytest.mark.parametrize("kind", ["기본", "빅엔디언", "BigTIFF"])
def test_tiff_orientation_tag_is_not_applied(kdir, orientation, kind):
    stored = _rng(15).integers(0, 256, size=(5, 8, 3), dtype=np.uint8)
    path = kdir / f"방향 {orientation} ({kind}).tif"
    tifffile.imwrite(
        path, stored, photometric="rgb",
        byteorder=">" if kind == "빅엔디언" else "<",
        bigtiff=(kind == "BigTIFF"),
        extratags=[(274, 3, 1, orientation, True)],
    )
    digest_before = hashlib.sha256(path.read_bytes()).hexdigest()
    out, info = read_image_with_info(path)
    assert np.array_equal(out, stored)
    assert info["orientation_tag"] == orientation
    assert (len(info["notes"]) == 1) == (orientation != 1)
    # 태그를 바꾸는 것은 메모리 사본뿐입니다. 원본 파일은 그대로여야 합니다.
    assert hashlib.sha256(path.read_bytes()).hexdigest() == digest_before


# ---------------------------------------------------------------------------
# TIFF 의 여러 저장 방식
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("compression", ["raw", "tiff_lzw", "tiff_adobe_deflate", "packbits"])
def test_tiff_compressions_written_by_pillow(kdir, compression):
    rgb = _rng(16).integers(0, 256, size=(40, 50, 3), dtype=np.uint8)
    path = kdir / f"스캔 ({compression}).tif"
    Image.fromarray(rgb).save(path, format="TIFF", compression=compression)
    assert np.array_equal(_no_warning_read(path), rgb)


def test_tiff_layout_variants_written_by_tifffile(kdir):
    rgb = _rng(17).integers(0, 256, size=(70, 90, 3), dtype=np.uint8)
    variants = {
        "빅엔디언": dict(byteorder=">"),
        "BigTIFF": dict(bigtiff=True),
        "타일": dict(tile=(32, 32)),
        "줄 묶음 7줄": dict(rowsperstrip=7),
    }
    for name, kwargs in variants.items():
        path = kdir / f"TIFF ({name}).tif"
        tifffile.imwrite(path, rgb, photometric="rgb", **kwargs)
        assert np.array_equal(_no_warning_read(path), rgb), name
    path = kdir / "TIFF (채널 분리 저장).tif"
    tifffile.imwrite(path, np.moveaxis(rgb, -1, 0), photometric="rgb", planarconfig="separate")
    assert np.array_equal(_no_warning_read(path), rgb)


def test_tiff_white_is_zero_reads_displayed_brightness(kdir):
    """'0 이 흰색'으로 저장된 TIFF 는 화면에 보이는 밝기(255 - 저장값)로 읽습니다."""
    stored = _rng(18).integers(0, 256, size=(6, 9), dtype=np.uint8)
    path = kdir / "0 이 흰색.tif"
    tifffile.imwrite(path, stored, photometric="miniswhite")
    out, info = read_image_with_info(path)
    for c in range(3):
        assert np.array_equal(out[..., c], 255 - stored)
    assert info["value_changes"] == []
    assert len(info["conversions"]) == 2      # 밝기 해석 + 회색조 → 3채널


# (65535 - v) // 256 을 손으로 계산한 값입니다. 예: 51200 → 14335 // 256 = 55, 65279 → 256 // 256 = 1.
BOUNDARY_8_WHITE_IS_ZERO = [255, 255, 255, 254, 254, 254, 253, 128, 127, 55, 1, 0, 0]


def make_gray16_tiff(pixels, photometric, byteorder="<"):
    """struct 만으로 압축 없는 16비트 회색조 TIFF(줄 묶음 하나)를 조립합니다.

    photometric: 0 은 '0 이 흰색'(WhiteIsZero), 1 은 '0 이 검정'(BlackIsZero).
    """
    h, w = pixels.shape
    data = pixels.astype(byteorder + "u2").tobytes()
    entries = [
        (256, 3, w),             # ImageWidth
        (257, 3, h),             # ImageLength
        (258, 3, 16),            # BitsPerSample
        (259, 3, 1),             # Compression = 없음
        (262, 3, photometric),   # PhotometricInterpretation
        (273, 4, None),          # StripOffsets (아래에서 채웁니다)
        (277, 3, 1),             # SamplesPerPixel
        (278, 3, h),             # RowsPerStrip
        (279, 4, len(data)),     # StripByteCounts
    ]
    data_offset = 8 + 2 + 12 * len(entries) + 4
    out = (b"II" if byteorder == "<" else b"MM") + struct.pack(byteorder + "HI", 42, 8)
    out += struct.pack(byteorder + "H", len(entries))
    for tag, typ, value in entries:
        if value is None:
            value = data_offset
        if typ == 3:      # SHORT 는 값 칸 4바이트의 앞 2바이트에 놓입니다
            out += struct.pack(byteorder + "HHIHH", tag, typ, 1, value, 0)
        else:
            out += struct.pack(byteorder + "HHII", tag, typ, 1, value)
    out += struct.pack(byteorder + "I", 0)
    assert len(out) == data_offset
    return out + data


def test_white_is_zero_boundary_table_is_inverted_floor_division():
    assert [(65535 - v) // 256 for v in BOUNDARY_16] == BOUNDARY_8_WHITE_IS_ZERO
    assert [255 - v for v in BOUNDARY_8] == BOUNDARY_8_WHITE_IS_ZERO


@pytest.mark.parametrize("byteorder", ["<", ">"])
def test_tiff_white_is_zero_16bit_reads_displayed_brightness(kdir, byteorder):
    """16비트 '0 이 흰색' TIFF 도 8비트와 같은 규칙(보이는 밝기)으로 읽습니다: (65535 - v) // 256.

    고치기 전에는 16비트만 뒤집히지 않은 채(v // 256) 읽히고, info 에는 바꿨다고 적혔습니다.
    """
    g16 = np.tile(np.array(BOUNDARY_16, np.uint16), (4, 1))
    path = kdir / "0 이 흰색 (16비트).tif"
    path.write_bytes(make_gray16_tiff(g16, photometric=0, byteorder=byteorder))
    with pytest.warns(ImageValueChangeWarning):      # 16비트 축소 경고는 그대로 납니다
        out = read_image(path)
    assert out.shape == (4, len(BOUNDARY_16), 3) and out.dtype == np.uint8
    for c in range(3):
        for y in range(4):
            assert out[y, :, c].tolist() == BOUNDARY_8_WHITE_IS_ZERO
    _, info = read_image_with_info(path)
    assert info["source_dtype"] == "uint16"
    assert info["source_value_range"] == (0, 65535)      # 뒤집기 전, 파일에 저장된 값의 범위
    assert sum("0 이 흰색" in c for c in info["conversions"]) == 1
    assert len(info["value_changes"]) == 1               # 16비트 축소


def test_tiff_black_is_zero_16bit_built_by_hand_is_not_inverted(kdir):
    """같은 조립 함수로 만든 '0 이 검정' 파일은 뒤집지 않고, 뒤집었다는 문장도 없습니다."""
    g16 = np.tile(np.array(BOUNDARY_16, np.uint16), (2, 1))
    path = kdir / "0 이 검정 (16비트).tif"
    path.write_bytes(make_gray16_tiff(g16, photometric=1))
    out, info = read_image_with_info(path)
    for c in range(3):
        assert out[0, :, c].tolist() == BOUNDARY_8
    assert not any("0 이 흰색" in c for c in info["conversions"])


def test_tiff_white_is_zero_16bit_written_by_tifffile(kdir):
    stored = _rng(31).integers(0, 65536, size=(21, 34), dtype=np.uint16)
    path = kdir / "0 이 흰색 (16비트, tifffile).tif"
    tifffile.imwrite(path, stored, photometric="miniswhite")
    out, info = read_image_with_info(path)
    expected = ((65535 - stored.astype(np.int64)) // 256).astype(np.uint8)
    for c in range(3):
        assert np.array_equal(out[..., c], expected)
    assert info["source_value_range"] == (int(stored.min()), int(stored.max()))


def test_tiff_white_is_zero_1bit_reads_displayed_brightness(kdir):
    """1비트 '0 이 흰색': 저장된 0 은 흰색(255), 1 은 검정(0)입니다."""
    bits = _rng(32).integers(0, 2, size=(11, 19)).astype(bool)
    path = kdir / "0 이 흰색 (1비트).tif"
    tifffile.imwrite(path, bits, photometric="miniswhite")
    out = _no_warning_read(path)
    expected = np.where(bits, 0, 255).astype(np.uint8)
    for c in range(3):
        assert np.array_equal(out[..., c], expected)
    _, info = read_image_with_info(path)
    assert sum("0 이 흰색" in c for c in info["conversions"]) == 1
    assert info["value_changes"] == []


def test_tiff_white_is_zero_same_rule_for_8bit_and_16bit(kdir):
    """같은 그림을 8비트(s)와 16비트(s × 257)로 저장하면 읽은 결과가 같아야 합니다.

    (65535 - 257 s) // 256 = (257 (255 - s)) // 256 = 255 - s 이므로 두 파일 모두 255 - s 입니다.
    """
    s = np.arange(256, dtype=np.uint8).reshape(16, 16)
    path8 = kdir / "0 이 흰색 (같은 그림, 8비트).tif"
    path16 = kdir / "0 이 흰색 (같은 그림, 16비트).tif"
    tifffile.imwrite(path8, s, photometric="miniswhite")
    tifffile.imwrite(path16, s.astype(np.uint16) * 257, photometric="miniswhite")
    out8, _ = read_image_with_info(path8)
    out16, _ = read_image_with_info(path16)
    assert np.array_equal(out8[..., 0], 255 - s)
    assert np.array_equal(out16, out8)


def test_tiff_white_is_zero_twelve_bit_data_reads_bright_and_says_so(kdir):
    """'0 이 흰색' 16비트 파일에 든 12비트 자료(최댓값 4095)는 240~255 로 밝게 읽힙니다."""
    g12 = np.array([[0, 1000, 2047, 4095]], np.uint16)
    path = kdir / "0 이 흰색 (12비트 자료).tif"
    path.write_bytes(make_gray16_tiff(g12, photometric=0))
    out, info = read_image_with_info(path)
    # 65535//256=255, 64535//256=252, 63488//256=248, 61440//256=240
    assert out[0, :, 0].tolist() == [255, 252, 248, 240]
    assert info["source_value_range"] == (0, 4095)
    msg = info["value_changes"][0]
    assert "4096" in msg and "밝게" in msg and "어둡게" not in msg


def test_multipage_tiff_reads_first_page_and_says_so(kdir):
    pages = _rng(19).integers(0, 256, size=(3, 12, 16, 3), dtype=np.uint8)
    path = kdir / "여러 쪽 (3쪽).tif"
    tifffile.imwrite(path, pages, photometric="rgb")
    out, info = read_image_with_info(path)
    assert np.array_equal(out, pages[0])
    assert info["n_pages"] == 3
    assert len(info["notes"]) == 1


# ---------------------------------------------------------------------------
# 형식은 확장자가 아니라 내용으로 판별합니다
# ---------------------------------------------------------------------------

def test_format_is_detected_from_content_not_extension(kdir):
    rgb = _rng(20).integers(0, 256, size=(9, 11, 3), dtype=np.uint8)
    buf = io.BytesIO()
    Image.fromarray(rgb).save(buf, format="PNG")
    path = kdir / "사실은 PNG.jpg"
    path.write_bytes(buf.getvalue())
    out, info = read_image_with_info(path)
    assert np.array_equal(out, rgb)
    assert info["format"] == "PNG"
