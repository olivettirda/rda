"""read_image / write_image: 한글·공백·괄호 경로에서 읽고 쓰기, 무손실 형식의 완전 일치.

기대값은 구현 출력이 아니라 정의에서 옵니다.
- 무손실 형식(PNG, TIFF, BMP): 다시 읽은 배열 == 저장한 배열.
- 우리 함수가 쓴 파일은 Pillow(다른 라이브러리)로 읽어도 같은 배열이어야 하고,
  Pillow 가 쓴 파일은 우리 함수로 읽어도 같은 배열이어야 합니다.
"""

import os
import struct

import numpy as np
import pytest
import tifffile
from PIL import Image, JpegImagePlugin

from plantimg.io import ImageWriteError, read_image, write_image

KOREAN_DIR = "한글 폴더 (1)"
KOREAN_STEM = "현미 600dpi (2)"


@pytest.fixture
def kdir(tmp_path):
    """한글·공백·괄호가 든 폴더."""
    d = tmp_path / KOREAN_DIR
    d.mkdir()
    return d


def _random_rgb(h=37, w=53, seed=0):
    """가로·세로가 다르고 0 과 255 가 들어 있는 무작위 RGB 영상."""
    rng = np.random.default_rng(seed)
    a = rng.integers(0, 256, size=(h, w, 3), dtype=np.uint8)
    a[0, 0] = (0, 0, 0)
    a[0, 1] = (255, 255, 255)
    a[1, 0] = (255, 0, 0)
    a[1, 1] = (0, 0, 255)
    return a


def _smooth_rgb(h=64, w=96):
    """부드럽게 변하는 영상(JPEG 근사값 확인용)."""
    y, x = np.mgrid[0:h, 0:w]
    r = (x * 255 // (w - 1)).astype(np.uint8)
    g = (y * 255 // (h - 1)).astype(np.uint8)
    b = ((x + y) * 255 // (w + h - 2)).astype(np.uint8)
    return np.dstack([r, g, b])


def _pillow_read(path):
    with Image.open(path) as im:
        return np.asarray(im.convert("RGB"))


# ---------------------------------------------------------------------------
# 무손실 형식
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("ext", [".png", ".tif", ".tiff", ".bmp", ".PNG", ".TIF", ".Tiff", ".BMP"])
def test_lossless_roundtrip_exact_on_korean_path(kdir, ext):
    rgb = _random_rgb()
    path = kdir / (KOREAN_STEM + ext)
    assert write_image(path, rgb) is None
    assert path.is_file()
    back = read_image(path)
    assert back.dtype == np.uint8
    assert back.shape == rgb.shape
    assert np.array_equal(back, rgb)


@pytest.mark.parametrize("ext", [".png", ".tif", ".bmp"])
def test_file_written_by_us_is_read_identically_by_pillow(kdir, ext):
    rgb = _random_rgb(seed=1)
    path = kdir / (KOREAN_STEM + ext)
    write_image(path, rgb)
    assert np.array_equal(_pillow_read(path), rgb)


@pytest.mark.parametrize("fmt, ext", [("PNG", ".png"), ("TIFF", ".tif"), ("BMP", ".bmp")])
def test_file_written_by_pillow_is_read_identically_by_us(kdir, fmt, ext):
    rgb = _random_rgb(seed=2)
    path = kdir / (KOREAN_STEM + ext)
    Image.fromarray(rgb).save(path, format=fmt)
    assert np.array_equal(read_image(path), rgb)


def test_channel_order_is_rgb_not_bgr(kdir):
    """빨강만 있는 영상: 우리 함수로 쓴 것을 Pillow 가 빨강으로, Pillow 가 쓴 것을 우리가 빨강으로 읽어야 합니다."""
    red = np.zeros((8, 12, 3), np.uint8)
    red[..., 0] = 255
    ours = kdir / "빨강 (우리).png"
    write_image(ours, red)
    with Image.open(ours) as im:
        assert im.convert("RGB").getpixel((0, 0)) == (255, 0, 0)
    theirs = kdir / "빨강 (Pillow).png"
    Image.new("RGB", (12, 8), (255, 0, 0)).save(theirs)
    got = read_image(theirs)
    assert got[0, 0].tolist() == [255, 0, 0]
    assert np.array_equal(got, red)


def test_returned_array_is_plain_writable_contiguous(kdir):
    rgb = _random_rgb()
    path = kdir / (KOREAN_STEM + ".png")
    write_image(path, rgb)
    back = read_image(path)
    assert isinstance(back, np.ndarray)
    assert back.ndim == 3 and back.shape[2] == 3
    assert back.flags.c_contiguous
    assert back.flags.writeable
    back[0, 0] = (1, 2, 3)  # 고쳐 써도 파일과 무관해야 합니다.
    assert np.array_equal(read_image(path), rgb)


def test_str_and_path_objects_both_work(kdir):
    rgb = _random_rgb()
    path = kdir / (KOREAN_STEM + ".png")
    write_image(str(path), rgb)
    assert np.array_equal(read_image(str(path)), rgb)
    assert np.array_equal(read_image(path), rgb)


def test_larger_image_roundtrip_exact(kdir):
    rgb = _random_rgb(h=301, w=517, seed=3)
    for ext in (".png", ".tif", ".bmp"):
        path = kdir / ("조금 큰 영상 (301x517)" + ext)
        write_image(path, rgb)
        assert np.array_equal(read_image(path), rgb)


def test_non_contiguous_input_is_written_correctly_and_not_modified(kdir):
    base = _random_rgb(h=40, w=60, seed=4)
    view = base[::2, ::-1]          # 건너뛰고 뒤집은 보기(연속 배열이 아님)
    assert not view.flags.c_contiguous
    expected = view.copy()
    before = base.copy()
    path = kdir / "보기 배열.png"
    write_image(path, view)
    assert np.array_equal(read_image(path), expected)
    assert np.array_equal(base, before)


# ---------------------------------------------------------------------------
# 확장자로 형식이 정해지는지(파일 머리의 표식으로 확인)
# ---------------------------------------------------------------------------

def test_extension_decides_format(kdir):
    rgb = _random_rgb()
    expected_magic = {
        ".png": b"\x89PNG\r\n\x1a\n",
        ".jpg": b"\xff\xd8\xff",
        ".jpeg": b"\xff\xd8\xff",
        ".JPG": b"\xff\xd8\xff",
        ".bmp": b"BM",
    }
    for ext, magic in expected_magic.items():
        path = kdir / ("형식 확인" + ext)
        write_image(path, rgb)
        assert path.read_bytes().startswith(magic), ext
    for ext in (".tif", ".tiff"):
        path = kdir / ("형식 확인" + ext)
        write_image(path, rgb)
        assert path.read_bytes()[:4] in (b"II*\x00", b"MM\x00*"), ext


def test_png_is_8bit_rgb(kdir):
    path = kdir / "색 형식.png"
    write_image(path, _random_rgb())
    data = path.read_bytes()
    assert data[12:16] == b"IHDR"
    bit_depth, color_type = data[24], data[25]
    assert bit_depth == 8
    assert color_type == 2      # 2 = RGB(알파·팔레트 아님)


def test_bmp_is_24bit(kdir):
    path = kdir / "색 형식.bmp"
    write_image(path, _random_rgb())
    (bits,) = struct.unpack("<H", path.read_bytes()[28:30])
    assert bits == 24


def test_tiff_is_rgb_lzw_strips_as_imagej_can_open(kdir):
    """ImageJ 1.54p 의 TiffDecoder 가 여는 조건: RGB 8비트, 압축 1·5·8·32773·32946, 타일 아님."""
    path = kdir / "ImageJ 용 (1).tif"
    rgb = _random_rgb(h=200, w=120, seed=5)
    write_image(path, rgb)
    with tifffile.TiffFile(path) as tf:
        page = tf.pages[0]
        tags = page.tags
        assert int(tags["Compression"].value) == 5          # LZW
        assert int(tags["PhotometricInterpretation"].value) == 2  # RGB
        assert tuple(tags["BitsPerSample"].value) == (8, 8, 8)
        assert int(tags["SamplesPerPixel"].value) == 3
        assert "TileWidth" not in tags and "TileOffsets" not in tags
        assert "StripOffsets" in tags
        assert len(tf.pages) == 1


# ---------------------------------------------------------------------------
# JPEG: 모양과 근사값
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("ext", [".jpg", ".jpeg", ".JPG"])
def test_jpeg_roundtrip_shape_and_approximate_values(kdir, ext):
    rgb = _smooth_rgb()
    path = kdir / (KOREAN_STEM + ext)
    write_image(path, rgb)
    back = read_image(path)
    assert back.dtype == np.uint8
    assert back.shape == rgb.shape
    diff = np.abs(back.astype(np.int16) - rgb.astype(np.int16))
    # 품질 95, 부드러운 영상: 평균 차이는 1 안팎, 가장 큰 차이도 한 자릿수여야 합니다.
    assert diff.mean() < 2.0
    assert diff.max() <= 16


def test_jpeg_default_is_quality_95_444(kdir):
    """색 윤곽선이 번지지 않도록 색차 표본화를 줄이지 않는지(4:4:4) Pillow 로 확인합니다."""
    path = kdir / "QA 그림 (1).jpg"
    write_image(path, _smooth_rgb())
    with Image.open(path) as im:
        assert im.format == "JPEG"
        assert im.mode == "RGB"
        assert JpegImagePlugin.get_sampling(im) == 0   # 0 = 4:4:4


def test_jpeg_quality_argument_changes_file_size(kdir):
    rgb = _random_rgb(h=120, w=160, seed=6)
    low = kdir / "품질 30.jpg"
    high = kdir / "품질 95.jpg"
    write_image(low, rgb, jpeg_quality=30)
    write_image(high, rgb)
    assert os.path.getsize(low) < os.path.getsize(high)
    err_low = np.abs(read_image(low).astype(int) - rgb).mean()
    err_high = np.abs(read_image(high).astype(int) - rgb).mean()
    assert err_high < err_low


@pytest.mark.parametrize("bad", [0, 101, -5, 95.0, "95", None, True])
def test_jpeg_quality_out_of_range_raises(kdir, bad):
    with pytest.raises(ValueError):
        write_image(kdir / "품질.jpg", _random_rgb(), jpeg_quality=bad)
    assert not (kdir / "품질.jpg").exists()


# ---------------------------------------------------------------------------
# 폴더, 덮어쓰기, 임시 파일
# ---------------------------------------------------------------------------

def test_missing_parent_folders_are_created(tmp_path):
    """정한 동작: 상위 폴더가 없으면 만듭니다."""
    path = tmp_path / KOREAN_DIR / "결과 (2026-12-07)" / "QA" / (KOREAN_STEM + ".png")
    assert not path.parent.exists()
    rgb = _random_rgb()
    write_image(path, rgb)
    assert np.array_equal(read_image(path), rgb)


def test_existing_file_is_overwritten(kdir):
    path = kdir / (KOREAN_STEM + ".png")
    first = _random_rgb(seed=7)
    second = _random_rgb(h=20, w=30, seed=8)
    write_image(path, first)
    write_image(path, second)
    assert np.array_equal(read_image(path), second)


def test_no_temporary_files_left_behind(kdir):
    for ext in (".png", ".tif", ".jpg", ".bmp"):
        write_image(kdir / (KOREAN_STEM + ext), _random_rgb())
    names = sorted(p.name for p in kdir.iterdir())
    assert names == sorted(KOREAN_STEM + ext for ext in (".png", ".tif", ".jpg", ".bmp"))


def test_parent_is_a_file_raises_oserror(kdir):
    blocker = kdir / "폴더가 아닌 파일"
    blocker.write_bytes(b"x")
    with pytest.raises(OSError):
        write_image(blocker / "안.png", _random_rgb())


def test_target_is_existing_folder_raises(kdir):
    folder = kdir / "폴더.png"
    folder.mkdir()
    with pytest.raises(ValueError):
        write_image(folder, _random_rgb())
    assert folder.is_dir()


# ---------------------------------------------------------------------------
# 잘못된 입력
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("name", ["영상.gif", "영상.webp", "영상.xyz", "영상", "영상.png.bak", "영상.pdf"])
def test_unknown_extension_raises_and_writes_nothing(kdir, name):
    with pytest.raises(ValueError) as excinfo:
        write_image(kdir / name, _random_rgb())
    assert isinstance(excinfo.value, ImageWriteError)
    assert list(kdir.iterdir()) == []


def _bad_arrays():
    rgb = np.zeros((4, 5, 3), np.uint8)
    return {
        "회색조 2차원": np.zeros((4, 5), np.uint8),
        "알파 4채널": np.zeros((4, 5, 4), np.uint8),
        "1채널 3차원": np.zeros((4, 5, 1), np.uint8),
        "4차원": np.zeros((2, 4, 5, 3), np.uint8),
        "1차원": np.zeros((15,), np.uint8),
        "높이 0": np.zeros((0, 5, 3), np.uint8),
        "너비 0": np.zeros((4, 0, 3), np.uint8),
        "실수": rgb.astype(np.float32),
        "실수64": rgb.astype(np.float64),
        "논리": rgb.astype(bool),
        "uint16": rgb.astype(np.uint16),
        "int8": rgb.astype(np.int8),
        "int32": rgb.astype(np.int32),
        "리스트": rgb.tolist(),
        "None": None,
        "문자열": "영상",
    }


@pytest.mark.parametrize("label", list(_bad_arrays().keys()))
def test_wrong_array_raises_and_writes_nothing(tmp_path, label):
    target = tmp_path / KOREAN_DIR / "새 폴더" / "틀린 배열.png"
    with pytest.raises(ValueError) as excinfo:
        write_image(target, _bad_arrays()[label])
    assert isinstance(excinfo.value, ImageWriteError)
    # 틀린 입력이면 폴더도 만들지 않습니다.
    assert not target.exists()
    assert not target.parent.exists()


def test_wrong_path_type_raises_typeerror():
    with pytest.raises(TypeError):
        write_image(None, np.zeros((4, 5, 3), np.uint8))
    with pytest.raises(TypeError):
        write_image(123, np.zeros((4, 5, 3), np.uint8))
