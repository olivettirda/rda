"""a01: 한글·공백·괄호가 들어간 경로에서 PNG·TIFF·JPEG 를 읽고 쓰는지 확인합니다(임시 기준).

docs/SPEC.md 8장:
    read_image(path) -> (H, W, 3) uint8, RGB. 한글 경로 가능. 실패하면 예외
    write_image(path, rgb) -> None. 확장자로 형식 결정. 한글 경로 가능

기대값의 출처: (가) 테스트가 직접 만든 배열(정답을 아는 값)과, plantimg 와 무관한 독립 읽기·쓰기
(Pillow)입니다. 무손실 형식(PNG, TIFF)은 완전 일치, JPEG 는 손실 형식이므로 근사 일치로 봅니다.
"""

from __future__ import annotations

import numpy as np
import pytest
from PIL import Image

from . import synth

LOSSLESS = [".png", ".tif", ".tiff"]
JPEG = [".jpg", ".jpeg"]

# JPEG 허용오차(매끈한 영상 기준). 품질 설정은 명세에 없으므로 넉넉히 잡았습니다.
# 이 파일의 매끈한 영상을 Pillow 품질 75(4:2:0)로 저장했을 때의 평균 절대 오차는 1 단계 미만입니다.
JPEG_MEAN_ABS = 3.0
JPEG_MAX_ABS = 40


def noisy_rgb(h=37, w=53):
    """채널마다 값이 다른 무작위 영상입니다(무손실 왕복 확인용. 고정 시드)."""
    rng = np.random.default_rng(synth.SEED)
    return rng.integers(0, 256, size=(h, w, 3), dtype=np.uint8)


def smooth_rgb(h=64, w=96):
    """매끈한 그라데이션 영상입니다(JPEG 확인용). 빨강이 크고 파랑이 작아 채널 순서를 가릴 수 있습니다."""
    yy, xx = np.mgrid[0:h, 0:w]
    r = 150 + 90 * xx / (w - 1)
    g = 60 + 100 * yy / (h - 1)
    b = 20 + 40 * (xx + yy) / (h + w - 2)
    return np.clip(np.rint(np.stack([r, g, b], axis=2)), 0, 255).astype(np.uint8)


def korean_path(korean_dir, ext):
    return korean_dir / ("벼 낟알 (3번) 시료" + ext)


def check_rgb_array(arr, shape):
    assert isinstance(arr, np.ndarray)
    assert arr.dtype == np.uint8, "uint8 이어야 합니다: %s" % arr.dtype
    assert arr.shape == shape, "모양이 (H, W, 3) 이어야 합니다: %s" % (arr.shape,)


def not_a_stub(info):
    """'아직 구현되지 않음'(NotImplementedError)은 기대한 예외로 치지 않습니다."""
    assert not isinstance(info.value, NotImplementedError), "함수가 아직 구현되지 않았습니다."


@pytest.mark.parametrize("ext", LOSSLESS)
def test_무손실_형식은_쓰고_읽으면_완전히_같다(api, korean_dir, ext):
    # 출처 (가): 직접 만든 배열.
    rgb = noisy_rgb()
    path = korean_path(korean_dir, ext)
    result = api.write_image(str(path), rgb)
    assert result is None
    assert path.is_file() and path.stat().st_size > 0, "파일이 만들어지지 않았습니다."
    back = api.read_image(str(path))
    check_rgb_array(back, rgb.shape)
    assert np.array_equal(back, rgb)


@pytest.mark.parametrize("ext", LOSSLESS)
def test_쓴_파일을_다른_프로그램으로_읽어도_같다(api, korean_dir, ext):
    # 출처 (가) + 독립 읽기(Pillow). 채널 순서(RGB)가 파일에 바르게 들어갔는지 확인합니다.
    rgb = noisy_rgb()
    path = korean_path(korean_dir, ext)
    api.write_image(str(path), rgb)
    with Image.open(path) as im:
        other = np.asarray(im.convert("RGB"))
    assert np.array_equal(other, rgb)


@pytest.mark.parametrize("ext", LOSSLESS)
def test_다른_프로그램이_쓴_파일을_읽는다(api, korean_dir, ext):
    # 출처 (가) + 독립 쓰기(Pillow).
    rgb = noisy_rgb()
    path = korean_path(korean_dir, ext)
    Image.fromarray(rgb).save(path)
    back = api.read_image(str(path))
    check_rgb_array(back, rgb.shape)
    assert np.array_equal(back, rgb)


def test_pathlib_경로도_받는다(api, korean_dir):
    """[가정] 경로는 str 과 pathlib.Path 를 모두 받습니다(명세에는 자료형이 없습니다)."""
    rgb = noisy_rgb()
    path = korean_path(korean_dir, ".png")
    api.write_image(path, rgb)
    assert np.array_equal(api.read_image(path), rgb)


@pytest.mark.parametrize("ext", JPEG)
def test_JPEG_는_쓰고_읽으면_거의_같다(api, korean_dir, ext):
    # 출처 (가): 직접 만든 매끈한 영상. JPEG 는 손실 형식이라 근사 일치만 봅니다.
    rgb = smooth_rgb()
    path = korean_path(korean_dir, ext)
    api.write_image(str(path), rgb)
    assert path.is_file() and path.stat().st_size > 0
    with open(path, "rb") as f:
        assert f.read(2) == b"\xff\xd8", "확장자가 jpg 인데 JPEG 파일이 아닙니다."
    back = api.read_image(str(path))
    check_rgb_array(back, rgb.shape)
    diff = np.abs(back.astype(int) - rgb.astype(int))
    assert diff.mean() <= JPEG_MEAN_ABS, "평균 절대 오차 %.2f" % diff.mean()
    assert diff.max() <= JPEG_MAX_ABS, "최대 절대 오차 %d" % diff.max()
    # 채널 순서: 빨강 평균(약 195)이 파랑 평균(약 40)보다 훨씬 커야 합니다.
    assert back[..., 0].mean() > back[..., 2].mean() + 100


def test_다른_프로그램이_쓴_JPEG_를_읽는다(api, korean_dir):
    # 출처 (가) + 독립 쓰기(Pillow, 품질 95). 복호기마다 반올림이 조금 다를 수 있어 근사 일치로 봅니다.
    rgb = smooth_rgb()
    path = korean_dir / "IMG_0001 (복사본).JPG"      # 카메라가 만드는 대문자 확장자
    Image.fromarray(rgb).save(path, format="JPEG", quality=95)
    back = api.read_image(str(path))
    check_rgb_array(back, rgb.shape)
    diff = np.abs(back.astype(int) - rgb.astype(int))
    assert diff.mean() <= JPEG_MEAN_ABS, "평균 절대 오차 %.2f" % diff.mean()
    assert back[..., 0].mean() > back[..., 2].mean() + 100


def test_회색조_파일도_3채널로_읽는다(api, korean_dir):
    # 출처 (다) SPEC 8장: read_image 는 항상 (H, W, 3) uint8 RGB. 회색조는 세 채널이 같은 값입니다.
    gray = noisy_rgb()[..., 0]
    path = korean_dir / "회색조 (8비트).png"
    Image.fromarray(gray).save(path)
    back = api.read_image(str(path))
    check_rgb_array(back, gray.shape + (3,))
    for ch in range(3):
        assert np.array_equal(back[..., ch], gray)


def test_투명도가_있는_파일도_3채널로_읽는다(api, korean_dir):
    # 출처 (다) SPEC 8장: (H, W, 3). 알파가 전부 255(불투명)이면 RGB 값은 그대로여야 합니다.
    rgb = noisy_rgb()
    rgba = np.dstack([rgb, np.full(rgb.shape[:2], 255, dtype=np.uint8)])
    path = korean_dir / "투명도 포함 (RGBA).png"
    Image.fromarray(rgba).save(path)
    back = api.read_image(str(path))
    check_rgb_array(back, rgb.shape)
    assert np.array_equal(back, rgb)


def test_없는_파일을_읽으면_예외(api, korean_dir):
    # 출처 (다) SPEC 8장: 실패하면 예외(None 을 돌려주면 안 됩니다).
    with pytest.raises(Exception) as info:
        api.read_image(str(korean_dir / "없는 파일 (0).png"))
    not_a_stub(info)


def test_영상이_아닌_파일을_읽으면_예외(api, korean_dir):
    # 출처 (다) SPEC 8장: 실패하면 예외.
    path = korean_dir / "영상 아님 (글).png"
    path.write_text("이것은 영상이 아닙니다.", encoding="utf-8")
    with pytest.raises(Exception) as info:
        api.read_image(str(path))
    not_a_stub(info)


def test_모르는_확장자로_쓰면_예외(api, korean_dir):
    """[가정] 확장자로 형식을 정하므로, 모르는 확장자는 조용히 넘어가지 않고 예외를 냅니다."""
    path = korean_dir / "결과 (1).모름"
    with pytest.raises(Exception) as info:
        api.write_image(str(path), noisy_rgb())
    not_a_stub(info)


def test_쓰기가_입력_배열을_바꾸지_않는다(api, korean_dir):
    # 출처 (가): 쓰기 전후의 배열이 같아야 합니다(RGB↔BGR 변환을 제자리에서 하면 안 됩니다).
    rgb = noisy_rgb()
    keep = rgb.copy()
    api.write_image(str(korean_path(korean_dir, ".png")), rgb)
    assert np.array_equal(rgb, keep)
