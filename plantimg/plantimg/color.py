"""색공간 변환: sRGB(D65) → CIELAB.

표본색 분류(segment.py)와 평균 색(ratio.py)이 함께 쓰는 기초 계산입니다.
이 파일의 식과 상수는 scikit-image 의 skimage.color.rgb2lab 기본값(D65, 2도 관측자)과
같게 맞췄습니다. 그래야 값을 다른 도구와 견줄 수 있기 때문입니다.
"""

import numpy as np

__all__ = ["rgb_to_lab", "lab_planes", "rgb_values_to_lab"]

# sRGB 전달 함수(감마)를 푸는 상수입니다(IEC 61966-2-1).
_SRGB_KNEE = 0.04045
_SRGB_SLOPE = 12.92
_SRGB_OFFSET = 0.055
_SRGB_GAMMA = 2.4

# 선형 RGB → CIE XYZ 행렬(ITU-R BT.709 원색, D65). skimage 와 같은 값입니다.
_XYZ_FROM_RGB = np.array(
    [
        [0.412453, 0.357580, 0.180423],
        [0.212671, 0.715160, 0.072169],
        [0.019334, 0.119193, 0.950227],
    ],
    dtype=np.float64,
)

# 기준 백색 D65(2도 관측자)의 XYZ. Y = 1 로 맞춘 값이며 skimage 와 같습니다.
_WHITE_D65 = np.array([0.95047, 1.0, 1.08883], dtype=np.float64)

# CIELAB 의 f(t) 가 세제곱근에서 직선으로 바뀌는 자리와 그 직선의 기울기입니다.
# CIE 의 정확한 값은 (6/29)^3 = 0.0088564..., (29/6)^2 / 3 = 7.78703... 이지만
# skimage 와 ImageJ(ColorSpaceConverter.java) 가 모두 아래의 반올림한 값을 쓰므로 그대로 따릅니다.
_LAB_EPS = 0.008856
_LAB_KAPPA = 7.787
_LAB_SHIFT = 16.0 / 116.0

# 한 번에 바꾸는 픽셀 수입니다. 임시 배열이 커지지 않게 하려는 것입니다.
_CHUNK_PIXELS = 1 << 18


def _make_linear_lut():
    """0~255 의 sRGB 값을 선형 빛의 세기(0~1)로 바꾸는 표를 만듭니다(float64)."""
    c = np.arange(256, dtype=np.float64) / 255.0
    low = c / _SRGB_SLOPE
    high = ((c + _SRGB_OFFSET) / (1.0 + _SRGB_OFFSET)) ** _SRGB_GAMMA
    return np.where(c > _SRGB_KNEE, high, low)


_LINEAR_LUT64 = _make_linear_lut()
_LINEAR_LUT32 = _LINEAR_LUT64.astype(np.float32)

# 행렬의 각 줄을 백색점으로 미리 나눠 둡니다(X/Xn, Y/Yn, Z/Zn 을 바로 얻습니다).
_M_NORM64 = _XYZ_FROM_RGB / _WHITE_D65[:, None]
_M_NORM32 = _M_NORM64.astype(np.float32)


def _f_inplace(t, dtype):
    """CIELAB 의 f(t) 를 계산합니다. t 는 연속 메모리 배열이어야 합니다."""
    f = np.cbrt(t)
    low = t <= dtype(_LAB_EPS)
    if low.any():
        f[low] = dtype(_LAB_KAPPA) * t[low] + dtype(_LAB_SHIFT)
    return f


def _lab_from_linear(rl, gl, bl, m, dtype):
    """선형 RGB 세 판(연속 메모리)에서 L*, a*, b* 세 판을 만듭니다."""
    f = []
    for i in range(3):
        # 곱셈과 덧셈을 하나씩 따로 합니다. 원소마다 계산 순서가 같아서, 영상을
        # 어떻게 잘라 넣어도 같은 픽셀은 같은 값이 나옵니다.
        t = rl * m[i, 0]
        t += gl * m[i, 1]
        t += bl * m[i, 2]
        f.append(_f_inplace(t, dtype))
    fx, fy, fz = f
    lightness = dtype(116.0) * fy
    lightness -= dtype(16.0)
    a = fx - fy
    a *= dtype(500.0)
    b = fy - fz
    b *= dtype(200.0)
    return lightness, a, b


def lab_planes(rgb):
    """uint8 RGB 배열 (..., 3) 을 L*, a*, b* 세 배열(float32, 모양은 rgb.shape[:-1])로 바꿉니다.

    rgb_to_lab 과 같은 계산이지만 세 판을 따로 돌려주고, 나누어 처리하지 않습니다.
    큰 영상은 부르는 쪽에서 줄 묶음으로 잘라 넣어야 합니다(segment.py 가 그렇게 씁니다).
    """
    arr = _check_uint8_rgb(rgb)
    rl = _LINEAR_LUT32.take(arr[..., 0])
    gl = _LINEAR_LUT32.take(arr[..., 1])
    bl = _LINEAR_LUT32.take(arr[..., 2])
    return _lab_from_linear(rl, gl, bl, _M_NORM32, np.float32)


def rgb_to_lab(rgb):
    """sRGB(D65) uint8 색을 CIELAB(L*, a*, b*) float32 로 바꿉니다.

    입력: (..., 3) 모양의 uint8 배열. 마지막 축이 R, G, B(0~255)입니다.
    출력: 같은 모양의 float32 배열. 마지막 축이 L*(0~100), a*, b* 입니다.

    식(skimage.color.rgb2lab 의 기본값과 같습니다)
    1) 감마 풀기: c = 값 / 255.
       c > 0.04045 이면 ((c + 0.055) / 1.055) ** 2.4, 아니면 c / 12.92.
    2) 선형 RGB → XYZ(ITU-R BT.709 원색, D65):
       X = 0.412453 R + 0.357580 G + 0.180423 B
       Y = 0.212671 R + 0.715160 G + 0.072169 B
       Z = 0.019334 R + 0.119193 G + 0.950227 B
    3) 백색점 D65(2도 관측자): Xn = 0.95047, Yn = 1.0, Zn = 1.08883 으로 나눕니다.
    4) f(t) = t ** (1/3) (t > 0.008856), 아니면 7.787 t + 16/116.
       L* = 116 f(Y/Yn) - 16,  a* = 500 (f(X/Xn) - f(Y/Yn)),  b* = 200 (f(Y/Yn) - f(Z/Zn)).

    정밀도: 속도와 메모리를 위해 float32 로 계산합니다. skimage(float64)와의 차이는
    2^24 가지 색 전부에서 L* 2.0e-5, a* 1.2e-4, b* 4.7e-5 이하였습니다
    (tools/bench_segment.py --check-lab 로 다시 잴 수 있습니다).

    ImageJ 와의 차이: ImageJ 1.54p 의 ColorSpaceConverter.java 는 행렬을 소수 넷째
    자리까지(0.4124, 0.3576, 0.1805 ...) 쓰고 백색점을 (95.0429, 100, 108.89) 로 둡니다.
    그 식을 그대로 옮겨 2^24 가지 색 전부에서 견주면 차이가 L* 0.008, a* 0.027,
    b* 0.018 이하(색차 0.033 이하)였습니다. ImageJ 를 실행해 잰 값은 아닙니다.

    색 값은 장비와 조명에 따라 달라집니다. 이 함수는 화면 표준(sRGB)을 가정한 환산일 뿐,
    측색계 값이 아닙니다(docs/SPEC.md 6장).
    """
    arr = _check_uint8_rgb(rgb)
    flat = arr.reshape(-1, 3)
    out = np.empty(flat.shape, dtype=np.float32)
    for start in range(0, flat.shape[0], _CHUNK_PIXELS):
        stop = start + _CHUNK_PIXELS
        lightness, a, b = lab_planes(flat[start:stop])
        out[start:stop, 0] = lightness
        out[start:stop, 1] = a
        out[start:stop, 2] = b
    return out.reshape(arr.shape)


def rgb_values_to_lab(values):
    """정수가 아닐 수도 있는 RGB 값(0~255 실수)을 CIELAB 으로 바꿉니다(float64).

    입력: (..., 3) 모양의 실수 배열. 출력: 같은 모양의 float64 배열.
    식은 rgb_to_lab 과 같고, 표를 쓰지 않고 감마 식을 바로 계산한다는 점만 다릅니다.
    표본색이 127.5 처럼 정수가 아닐 때 씁니다. 범위(0~255)는 부르는 쪽에서 확인합니다.
    """
    v = np.asarray(values, dtype=np.float64)
    if v.shape[-1:] != (3,):
        raise ValueError(
            "색은 마지막 축의 길이가 3(R, G, B)이어야 합니다. 받은 모양: %s" % (v.shape,)
        )
    c = v / 255.0
    lin = np.where(
        c > _SRGB_KNEE,
        ((c + _SRGB_OFFSET) / (1.0 + _SRGB_OFFSET)) ** _SRGB_GAMMA,
        c / _SRGB_SLOPE,
    )
    rl = np.ascontiguousarray(lin[..., 0])
    gl = np.ascontiguousarray(lin[..., 1])
    bl = np.ascontiguousarray(lin[..., 2])
    lightness, a, b = _lab_from_linear(
        np.atleast_1d(rl), np.atleast_1d(gl), np.atleast_1d(bl), _M_NORM64, np.float64
    )
    out = np.stack([lightness, a, b], axis=-1)
    return out.reshape(v.shape)


def _check_uint8_rgb(rgb):
    """(..., 3) uint8 배열인지 확인하고 numpy 배열로 돌려줍니다."""
    arr = np.asarray(rgb)
    if arr.dtype != np.uint8:
        raise TypeError(
            "RGB 영상은 uint8(0~255) 배열이어야 합니다. 받은 자료형: %s" % (arr.dtype,)
        )
    if arr.ndim < 1 or arr.shape[-1] != 3:
        raise ValueError(
            "RGB 영상은 마지막 축의 길이가 3(R, G, B)이어야 합니다. 받은 모양: %s"
            % (arr.shape,)
        )
    return arr
