"""read_image 가 읽지 못하는 파일에서 None 이 아니라 예외를 내는지 확인합니다.

없는 파일, 폴더, 빈 파일, 영상이 아닌 파일, 잘린(깨진) 파일, 지원하지 않는 형식.
"""

import io
import struct
import zlib

import numpy as np
import pytest
import tifffile
from PIL import Image

from plantimg.io import (
    ImageNotFoundError,
    ImageReadError,
    read_image,
    read_image_with_info,
)

KOREAN_DIR = "한글 폴더 (1)"


@pytest.fixture
def kdir(tmp_path):
    d = tmp_path / KOREAN_DIR
    d.mkdir()
    return d


def _rgb(h=64, w=96, seed=0):
    return np.random.default_rng(seed).integers(0, 256, size=(h, w, 3), dtype=np.uint8)


def _encoded(fmt, rgb=None, **kwargs):
    """Pillow 로 만든 정상 파일의 바이트."""
    buf = io.BytesIO()
    Image.fromarray(_rgb() if rgb is None else rgb).save(buf, format=fmt, **kwargs)
    return buf.getvalue()


# ---------------------------------------------------------------------------
# 예외의 종류
# ---------------------------------------------------------------------------

def test_exception_classes_can_be_caught_as_oserror_or_valueerror():
    assert issubclass(ImageReadError, OSError)
    assert issubclass(ImageReadError, ValueError)
    assert issubclass(ImageNotFoundError, ImageReadError)
    assert issubclass(ImageNotFoundError, FileNotFoundError)


def test_missing_file_raises_file_not_found(kdir):
    path = kdir / "없는 파일 (1).png"
    with pytest.raises(FileNotFoundError) as excinfo:
        read_image(path)
    assert isinstance(excinfo.value, ImageNotFoundError)
    assert "없는 파일 (1).png" in str(excinfo.value)     # 어느 파일인지 문구에 나와야 합니다.


def test_missing_folder_raises_file_not_found(tmp_path):
    with pytest.raises(FileNotFoundError):
        read_image(tmp_path / "없는 폴더" / "영상.tif")


def test_folder_path_raises(kdir):
    with pytest.raises(ImageReadError):
        read_image(kdir)


def test_empty_file_raises(kdir):
    path = kdir / "빈 파일.png"
    path.write_bytes(b"")
    with pytest.raises(ImageReadError):
        read_image(path)


@pytest.mark.parametrize("wrong", [None, 123, 4.5])
def test_wrong_path_type_raises_typeerror(wrong):
    with pytest.raises(TypeError):
        read_image(wrong)


# ---------------------------------------------------------------------------
# 영상이 아닌 파일
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("name, content", [
    ("메모.png", "이것은 영상이 아니라 글입니다.\n".encode("utf-8") * 20),
    ("표.jpg", "영상 이름,물체 번호,면적\n현미 (1).png,1,12.3\n".encode("utf-8-sig")),
    ("무작위.tif", bytes(np.random.default_rng(1).integers(0, 256, size=4096, dtype=np.uint8))),
    ("영.bmp", b"\x00" * 1024),
    ("BM 으로 시작하는 글.bmp", b"BMW is not a bitmap. " * 50),
    ("압축 파일.png", b"PK\x03\x04" + b"\x00" * 200),
])
def test_non_image_file_raises(kdir, name, content):
    path = kdir / name
    path.write_bytes(content)
    with pytest.raises(ImageReadError):
        read_image(path)


@pytest.mark.parametrize("name, magic", [
    ("머리만 PNG.png", b"\x89PNG\r\n\x1a\n"),
    ("머리만 JPEG.jpg", b"\xff\xd8\xff\xe0"),
    ("머리만 TIFF.tif", b"II*\x00"),
    ("머리만 TIFF (MM).tif", b"MM\x00*"),
    ("머리만 BMP.bmp", b"BM" + struct.pack("<IHHII", 1000, 0, 0, 54, 40)),
])
def test_right_magic_but_garbage_body_raises(kdir, name, magic):
    junk = bytes(np.random.default_rng(2).integers(0, 256, size=2000, dtype=np.uint8))
    for body in (b"", junk):
        path = kdir / name
        path.write_bytes(magic + body)
        with pytest.raises(ImageReadError):
            read_image(path)


@pytest.mark.parametrize("fmt, ext", [("GIF", ".gif"), ("WEBP", ".webp")])
def test_other_image_formats_are_refused(kdir, fmt, ext):
    """읽는 형식은 PNG, TIFF, JPEG, BMP 넷입니다. 다른 영상 형식은 예외입니다(확장자를 바꿔도 같습니다)."""
    data = _encoded(fmt)
    for name in ("다른 형식" + ext, "다른 형식인데 이름만.png"):
        path = kdir / name
        path.write_bytes(data)
        with pytest.raises(ImageReadError):
            read_image(path)


# ---------------------------------------------------------------------------
# 잘린(깨진) 파일
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("fmt, ext, kwargs", [
    ("PNG", ".png", {}),
    ("JPEG", ".jpg", {"quality": 95}),
    ("TIFF", ".tif", {}),
    ("TIFF", ".tif", {"compression": "tiff_lzw"}),
    ("BMP", ".bmp", {}),
])
@pytest.mark.parametrize("fraction", [0.1, 0.5, 0.9])
def test_truncated_file_raises(kdir, fmt, ext, kwargs, fraction):
    data = _encoded(fmt, **kwargs)
    cut = data[: int(len(data) * fraction)]
    path = kdir / f"잘린 파일 ({fmt} {int(fraction * 100)}%){ext}"
    path.write_bytes(cut)
    with pytest.raises(ImageReadError):
        read_image(path)


def test_truncated_file_whose_tags_are_at_the_end_raises(kdir):
    """태그 목록(IFD)이 파일 끝에 있는 TIFF 가 잘리면 태그 목록이 파일 밖을 가리킵니다."""
    rgb = _rgb()
    buf = io.BytesIO()
    tifffile.imwrite(buf, rgb, photometric="rgb")
    data = buf.getvalue()
    (ifd_offset,) = struct.unpack("<I", data[4:8])
    # 머리가 가리키는 태그 목록의 위치를 파일 길이보다 뒤로 고칩니다.
    broken = data[:4] + struct.pack("<I", len(data) + 100) + data[8:]
    path = kdir / "태그 목록이 밖을 가리키는.tif"
    path.write_bytes(broken)
    with pytest.raises(ImageReadError):
        read_image(path)
    assert ifd_offset < len(data)


def test_png_without_end_chunk_raises(kdir):
    """IEND 청크가 없는 PNG(전송이 끊긴 파일)."""
    data = _encoded("PNG")
    assert data[-8:-4] == b"IEND"
    path = kdir / "끝이 없는.png"
    path.write_bytes(data[:-12])
    with pytest.raises(ImageReadError):
        read_image(path)


def test_jpeg_without_end_marker_raises(kdir):
    """끝 표시(EOI, FF D9)가 없는 JPEG."""
    data = _encoded("JPEG", quality=95)
    assert data[-2:] == b"\xff\xd9"
    path = kdir / "끝이 없는.jpg"
    path.write_bytes(data[:-2])
    with pytest.raises(ImageReadError):
        read_image(path)


def test_png_with_corrupted_pixel_data_raises(kdir):
    """압축된 픽셀 자료가 망가진 PNG(구조는 멀쩡하지만 풀리지 않습니다)."""
    def chunk(ctype, data):
        return struct.pack(">I", len(data)) + ctype + data + struct.pack(">I", zlib.crc32(ctype + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", 16, 16, 8, 2, 0, 0, 0)
    bad = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", b"not zlib data at all" * 5) + chunk(b"IEND", b"")
    path = kdir / "픽셀이 망가진.png"
    path.write_bytes(bad)
    with pytest.raises(ImageReadError):
        read_image(path)


# ---------------------------------------------------------------------------
# 값을 정할 수 없어 읽지 않는 영상
# ---------------------------------------------------------------------------

def test_cmyk_jpeg_is_refused(kdir):
    cmyk = np.random.default_rng(3).integers(0, 256, size=(16, 16, 4), dtype=np.uint8)
    path = kdir / "인쇄용 CMYK.jpg"
    Image.fromarray(cmyk, mode="CMYK").save(path, format="JPEG", quality=95)
    with pytest.raises(ImageReadError) as excinfo:
        read_image(path)
    assert "CMYK" in str(excinfo.value)


def test_cmyk_tiff_is_refused(kdir):
    cmyk = np.random.default_rng(4).integers(0, 256, size=(8, 8, 4), dtype=np.uint8)
    path = kdir / "인쇄용 CMYK.tif"
    tifffile.imwrite(path, cmyk, photometric="separated")
    with pytest.raises(ImageReadError) as excinfo:
        read_image(path)
    assert "CMYK" in str(excinfo.value)


@pytest.mark.parametrize("label, array", [
    ("실수 32비트", np.random.default_rng(5).random((6, 8), dtype=np.float32)),
    ("실수 64비트", np.random.default_rng(5).random((6, 8))),
    ("부호 있는 16비트", np.random.default_rng(5).integers(-3000, 3000, size=(6, 8), dtype=np.int16)),
    ("정수 32비트", np.random.default_rng(5).integers(0, 2**31 - 1, size=(6, 8), dtype=np.uint32)),
])
def test_unsupported_sample_types_are_refused(kdir, label, array):
    path = kdir / f"현미경 ({label}).tif"
    tifffile.imwrite(path, array)
    with pytest.raises(ImageReadError):
        read_image(path)


def test_read_image_with_info_raises_the_same_way(kdir):
    with pytest.raises(ImageNotFoundError):
        read_image_with_info(kdir / "없음.png")
    path = kdir / "글.png"
    path.write_bytes(b"hello")
    with pytest.raises(ImageReadError):
        read_image_with_info(path)
