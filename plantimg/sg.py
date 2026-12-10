"""SmartGrain 논문 정의로 재는 종자 형태(SG 방식)와 까락·지경 제거.

근거 문서는 docs/SPEC_추가_SG방식_종자형태.md(이하 '추가 명세')입니다. 정의는 Tanabata 등(2012) Plant Physiology
160:1871-1880 의 'Algorithm for Image Processing and Measurement of Seed Shape Parameters' 절에 공개된 내용만으로
썼습니다. SmartGrain 실행 파일을 분석해 얻은 것은 쓰지 않았습니다.

공개 함수(plantimg.api 가 같은 객체를 내보냅니다)
- measure_objects_sg(mask, mm_per_px=None, labels=None) : 물체마다 SG_ 값 7개와 그림용 좌표 SG_draw
- remove_thin_parts(mask, iterations=0, kernel="rect")   : 까락·지경처럼 가는 부분을 지웁니다(침식 뒤 팽창)

기존 measure_objects(ImageJ 정의)는 바꾸지 않습니다. SG 값은 픽셀 중심을 잇는 OpenCV 윤곽 다각형으로 재고,
ImageJ 정의는 픽셀 모서리를 따라 잽니다. 그래서 SG_ 값이 ImageJ 정의 열(Feret, MinFeret, Area, Perim., Circ.)과
다른 것이 정상이며, 맞추지 않습니다(추가 명세 5장). 좌표는 OpenCV 방식(정수 좌표 = 픽셀 중심)이라 ImageJ 방식
X, Y 와는 반 픽셀 다릅니다.

추가 명세 7장 참조 구현과의 관계
- 7장 코드는 글자 그대로 tools/reference/sg_reference.py 에 두었습니다(대조 기준). 계산식과 규칙 1~5 는 그것과
  같고, 두 코드의 값이 같은지 tests/unit/test_sg_shape_extra.py 가 봅니다.
- 다른 점 세 가지(값은 같습니다)
  1. 폭 계산(_widest_perpendicular_chord): 같은 식을 '변마다 그 변이 걸치는 꼭짓점 위치'에서만 계산합니다.
     7장 코드는 모든 꼭짓점 위치 x 모든 변을 계산해 시간이 윤곽점 수의 제곱으로 늘어납니다(2026-12-10 이 PC 에서
     윤곽점 30,324개인 물체가 7장 코드 8.2초, 이 구현 0.03초). 계산하는 식이 같아 값은 비트까지 같습니다.
  2. 입력 검사: mm_per_px 는 measure_objects 와 같은 규칙으로 보고, mask·labels 는 2차원인지, labels 는 정수형인지,
     번호 하나가 8-연결 한 덩어리인지 봅니다. 잘못된 입력은 ValueError 로 알립니다. 빈 배열이면 [] 입니다.
     remove_thin_parts 의 세기는 정수만 받습니다(bool, 실수, 글자는 거절).
  3. mask 만 줄 때의 물체 번호: plantimg.measure.label_objects 와 같은 ImageJ 순서입니다. 그래서 measure_objects(mask)
     의 'Label' 과 이 함수의 'label' 이 같으면 같은 물체입니다. 7장 코드는 cv2.connectedComponents 순서라, 물체는
     같아도 번호가 다를 수 있습니다.

결과표에 대한 사용자 결정(2026-12-10. 결과표는 SG 3단계에서, 화면은 같은 날 SG 화면 단계에서 넣었습니다)
- 결과표에는 SG_TABLE_KEYS 의 여섯(길이, 폭, 장폭비, 면적, 둘레, 원형도)을 이 순서로 표 맨 끝에 둡니다.
- SG_DS(교점-중심 거리)는 놓인 방향에 따라 1 px 남짓 달라져 이 함수의 반환값에만 두고 결과표에는 넣지 않습니다.
- 까락·지경 제거의 기본값: 레시피·처리 흐름·화면은 세기 0(끔), 요소 모양 'disk'(원형), 세기 범위 0~15
  (THIN_DEFAULT_KERNEL, THIN_MAX_ITERATIONS). 공개 함수 remove_thin_parts 의 인자 기본값은 추가 명세 7장대로
  kernel="rect" 이고, 함수 자체는 세기의 위 한계를 두지 않습니다(0~15 는 설정의 범위입니다).
"""

from __future__ import annotations

import math
import numbers

import cv2
import numpy as np
from scipy import ndimage

from .measure import _MAX_DIRECT_LABEL, _as_binary, _check_mm_per_px, _label_with_boxes

__all__ = [
    "measure_objects_sg",
    "remove_thin_parts",
    "SG_VALUE_KEYS",
    "SG_TABLE_KEYS",
    "THIN_KERNELS",
    "THIN_DEFAULT_KERNEL",
    "THIN_MAX_ITERATIONS",
]

# 함수가 돌려주는 값(길이는 mm_per_px 를 주면 mm, 넓이는 mm^2, 비율은 단위 없음). 추가 명세 7장과 같은 순서입니다.
SG_VALUE_KEYS = ("SG_AS", "SG_PL", "SG_L", "SG_W", "SG_LWR", "SG_CS", "SG_DS")

# 결과표에 넣는 여섯 값과 그 순서(사용자 결정 2026-12-10): 길이_SG, 폭_SG, 장폭비_SG, 면적_SG, 둘레_SG, 원형도_SG.
# SG_DS 는 넣지 않습니다.
SG_TABLE_KEYS = ("SG_L", "SG_W", "SG_LWR", "SG_AS", "SG_PL", "SG_CS")

# 까락·지경 제거의 요소 모양. "rect" = 3x3 정사각형, "disk" = 지름 2N + 1 의 원판.
THIN_KERNELS = ("rect", "disk")
# 레시피·처리 흐름·화면의 요소 모양 기본값(사용자 결정 2026-12-10). 공개 함수의 인자 기본값("rect")과는 다릅니다.
THIN_DEFAULT_KERNEL = "disk"
# 레시피·화면에서 고를 수 있는 세기의 위 한계(사용자 결정 2026-12-10: 정수 0~15).
THIN_MAX_ITERATIONS = 15

# 폭 계산에서 한 번에 다루는 (변, 위치) 쌍의 수. 메모리를 묶어 두려는 값이며 결과에는 영향이 없습니다.
_CHORD_CHUNK = 1 << 20


# ---------------------------------------------------------------------------
# 까락·지경 제거
# ---------------------------------------------------------------------------

def remove_thin_parts(mask, iterations=0, kernel="rect"):
    """까락·지경처럼 가는 부분을 지웁니다(침식 뒤 같은 만큼 팽창). 논문의 cvErode -> cvDilate 에 해당합니다.

    매개변수
        mask       : 2차원 배열. 0 이 아닌 곳이 물체입니다(bool, uint8 등). 바꾸지 않습니다.
        iterations : 세기 N(0 이상의 정수). 0 이면 아무것도 하지 않습니다. 폭이 2N + 1 픽셀에 못 미치는 부분이
                     사라집니다. bool, 실수(2.0 포함), 글자는 받지 않습니다.
        kernel     : "rect" - 3x3 정사각형 요소로 N 회 침식, N 회 팽창(OpenCV 함수의 기본 요소). 비스듬한 부분은
                              더 넓은 것까지 지웁니다(세기 3 에서 45도로 놓인 폭 8 px 띠가 모두 사라졌고,
                              0도로 놓인 같은 띠와 "disk" 로 처리한 띠는 남았습니다).
                     "disk" - 지름 2N + 1 픽셀의 원판 요소(중심에서 N + 0.5 안의 픽셀)로 1 회 침식, 1 회 팽창.
                              낟알이 놓인 방향의 영향이 작습니다. N = 1 이면 "rect" 와 같습니다.

    돌려주는 값
        mask 와 모양이 같은 새 bool 배열. 원래 없던 픽셀은 생기지 않습니다. 가는 부분뿐 아니라 뾰족한 끝도
        조금 깎입니다. 빈 배열이면 같은 모양의 빈 bool 배열입니다.

    영상 테두리(추가 명세 7장 코드 그대로의 동작)
        OpenCV 의 기본 테두리 처리 때문에 침식할 때 영상 밖을 물체로 봅니다. 그래서 영상 테두리를 따라 붙은 가는
        띠는 지워지지 않습니다(테두리에 수직으로 닿은 까락은 지워집니다). 처리 흐름에서 쓸 때는 영상 밖을 배경으로
        보도록 둘레를 덧대어 부릅니다(처리 흐름의 몫입니다. SG 2단계에서 plantimg/pipeline.py 에 넣었습니다).

    예외
        ValueError : iterations 가 0 이상의 정수가 아니거나, kernel 이 "rect"·"disk" 가 아니거나, mask 가 2차원이
                     아닐 때.
    """
    n = _check_iterations(iterations)
    if not isinstance(kernel, str) or kernel not in THIN_KERNELS:
        raise ValueError(
            "kernel(요소 모양)은 'rect'(정사각형) 또는 'disk'(원형)이어야 합니다. 받은 값: %r" % (kernel,)
        )
    arr = np.asarray(mask)
    if arr.ndim != 2:
        raise ValueError(
            "마스크는 2차원 배열이어야 합니다. 받은 배열의 모양: %s" % (arr.shape,)
        )
    m = arr.astype(bool)
    if n == 0 or m.size == 0:
        return m                                     # astype 이 이미 새 배열입니다(입력과 메모리를 같이 쓰지 않음)
    src = m.astype(np.uint8)
    if kernel == "rect":
        k = np.ones((3, 3), np.uint8)
        return cv2.dilate(cv2.erode(src, k, iterations=n), k, iterations=n).astype(bool)
    yy, xx = np.ogrid[-n:n + 1, -n:n + 1]
    k = (xx * xx + yy * yy <= n * n + n).astype(np.uint8)   # 지름 2N + 1 의 원판(라이브러리 판과 무관하게 같은 모양)
    return cv2.dilate(cv2.erode(src, k), k).astype(bool)


def _check_iterations(iterations):
    """세기(iterations)가 0 이상의 정수인지 보고 int 로 돌려드립니다. bool 과 실수는 거절합니다."""
    if isinstance(iterations, (bool, np.bool_)) or not isinstance(iterations, numbers.Integral):
        raise ValueError(
            "iterations(세기)는 0 이상의 정수여야 합니다. 받은 값: %r" % (iterations,)
        )
    n = int(iterations)
    if n < 0:
        raise ValueError(
            "iterations(세기)는 0 이상이어야 합니다. 받은 값: %d" % n
        )
    return n


# ---------------------------------------------------------------------------
# SG 방식 계측
# ---------------------------------------------------------------------------

def measure_objects_sg(mask, mm_per_px=None, labels=None):
    """물체마다 SmartGrain 논문 정의로 형태 값을 잽니다(추가 명세 3장).

    매개변수
        mask      : 2차원 배열. 0 이 아닌 곳이 물체입니다. 물체는 8-연결로 묶고, 번호는 plantimg.measure.label_objects
                    와 같은 ImageJ 순서(영상을 위에서 아래로, 왼쪽에서 오른쪽으로 훑을 때 물체를 처음 만나는 순서)
                    입니다. 그래서 measure_objects(mask) 의 'Label' 과 번호가 같으면 같은 물체입니다.
                    labels 를 주면 mask 는 보지 않습니다(None 이어도 됩니다).
        mm_per_px : 한 픽셀의 길이(mm). None 이면 픽셀 단위입니다. measure_objects 와 같은 규칙으로 확인합니다
                    (0 보다 큰 유한한 수. bool·글자는 거절).
        labels    : 2차원 정수 라벨 영상(0 = 배경, 양의 정수 = 물체 번호). 주면 그 번호대로 잽니다(붙은 물체를 나눈
                    결과 등). 번호 하나는 8-연결 한 덩어리여야 합니다. 맞닿은 물체도 번호가 다르면 각각 혼자 있는
                    것처럼 잽니다. 빈 번호는 건너뜁니다.

    돌려주는 값
        물체마다 dict 하나인 목록(mask 만 주면 번호 순서, labels 를 주면 번호가 작은 것부터). 물체가 없으면 [].
        키
          label   물체 번호(int)
          SG_AS   넓이: 윤곽점(픽셀 중심)을 차례로 이은 다각형의 넓이. 물체 안의 구멍은 채워서 셉니다
          SG_PL   둘레: 같은 다각형의 둘레
          SG_L    길이: 윤곽점 두 개 사이 거리의 최댓값(규칙 1)
          SG_W    폭: 길이 선분에 수직인 단면 가운데 가장 긴 것(규칙 2, 3)
          SG_LWR  장폭비 = SG_L / SG_W
          SG_CS   원형도 = 4 pi SG_AS / SG_PL^2
          SG_DS   길이·폭 선분의 교점(IS)과 윤곽점 평균(CG) 사이 거리. 결과표에는 넣지 않습니다
          SG_draw QA 그림용 좌표(항상 픽셀, OpenCV 방식): {"L": [[x, y], [x, y]], "W": [[x, y], [x, y]],
                  "CG": [x, y], "IS": [x, y]}. 잴 수 없는 물체는 None
        길이는 mm_per_px 를 주면 mm, 넓이는 mm^2 이고, 장폭비와 원형도는 단위가 없습니다.
        잴 수 없는 물체(윤곽점 3개 미만, 넓이 0, 길이 0. 예: 한 픽셀, 한 줄짜리)는 행을 빼지 않고 값을 NaN 으로
        둡니다(규칙 4).

    예외
        ValueError : mm_per_px 가 잘못됐거나, mask·labels 가 2차원이 아니거나, labels 가 정수형이 아니거나(bool 도
                     거절), 음수 번호가 있거나, 번호 하나가 두 덩어리 이상으로 떨어져 있을 때.
    """
    scale = _check_mm_per_px(mm_per_px)
    s = 1.0 if scale is None else scale
    out = []
    if labels is None:
        binary = _as_binary(mask)
        if binary.size == 0:
            return out
        lab, boxes = _label_with_boxes(binary)
        for label, bx, by, w, h in boxes:
            obj = lab[by:by + h, bx:bx + w] == label
            out.append(_measure_object(obj, bx, by, int(label), s))
        return out

    lab, names = _check_labels(labels)
    if lab.size == 0:
        return out
    for index, found in enumerate(ndimage.find_objects(lab)):
        if found is None:
            continue
        sy, sx = found
        label = index + 1
        name = names[label] if names is not None else label
        obj = lab[sy, sx] == label
        pieces, _ = cv2.connectedComponents(
            np.ascontiguousarray(obj).view(np.uint8), connectivity=8, ltype=cv2.CV_32S
        )
        if pieces - 1 != 1:
            raise ValueError(
                "라벨 %d 번이 %d 덩어리로 떨어져 있습니다. 번호 하나는 8-연결 한 덩어리여야 "
                "합니다. 떨어진 덩어리에는 다른 번호를 붙여 주십시오." % (name, pieces - 1)
            )
        out.append(_measure_object(obj, sx.start, sy.start, int(name), s))
    return out


def _check_labels(labels):
    """라벨 영상을 확인해 (find_objects 에 넘길 배열, 번호 이름표 또는 None)을 돌려드립니다.

    번호가 아주 크면(_MAX_DIRECT_LABEL 초과) measure_labels 와 같이 있는 번호만 1, 2, 3, ... 으로 줄이고,
    이름표(names[줄인 번호] = 원래 번호)로 결과의 'label' 을 원래 번호로 적습니다.
    """
    arr = np.asarray(labels)
    if arr.ndim != 2:
        raise ValueError(
            "라벨 영상은 2차원 배열이어야 합니다. 받은 배열의 모양: %s" % (arr.shape,)
        )
    if arr.dtype == np.bool_ or not np.issubdtype(arr.dtype, np.integer):
        raise ValueError(
            "라벨 영상은 정수 배열이어야 합니다. 받은 자료형: %s" % arr.dtype
        )
    if arr.size == 0:
        return arr, None
    if np.issubdtype(arr.dtype, np.signedinteger) and int(arr.min()) < 0:
        raise ValueError(
            "라벨 영상에 음수 번호가 있습니다. 배경은 0, 물체는 양의 정수로 주십시오."
        )
    if int(arr.max()) <= _MAX_DIRECT_LABEL:
        return arr, None
    values, inverse = np.unique(arr, return_inverse=True)
    small = inverse.reshape(arr.shape).astype(np.int32)
    if values[0] != 0:
        small += 1                                   # 배경(0)이 없는 영상
        return small, [None] + [int(v) for v in values]
    return small, [int(v) for v in values]


def _measure_object(obj, left, top, label, s):
    """물체 하나(경계 상자로 자른 bool 배열)의 바깥 윤곽을 얻어 잽니다. left, top 은 상자의 왼쪽 위 좌표입니다."""
    crop = np.pad(obj.astype(np.uint8), 1)          # 테두리 1픽셀을 비워 윤곽 추적이 잘리지 않게 합니다
    cnts, _ = cv2.findContours(crop, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    cnt = max(cnts, key=cv2.contourArea) + np.array([left - 1, top - 1], np.int32)
    row = {"label": label}
    row.update(_measure_contour(cnt, s))
    return row


def _length_pair(hull):
    """볼록껍질 꼭짓점 가운데 가장 먼 두 점을 돌려드립니다(규칙 1).

    같은 길이의 쌍이 여럿이면, 쌍마다 (y, x)가 작은 점을 앞에 두고 (y0, x0, y1, x1)이 사전순으로 가장 앞선
    쌍을 고릅니다. 윤곽 위 두 점 사이 최대 거리는 항상 볼록껍질 꼭짓점 사이에서 나오므로 껍질만 보면 됩니다.
    돌려주는 값: (앞 점 [x, y], 뒤 점 [x, y], 거리의 제곱) 또는 모든 점이 같으면 None.
    """
    h = hull.astype(np.int64)
    d2 = ((h[:, None, :] - h[None, :, :]) ** 2).sum(-1)
    best = int(d2.max())
    if best == 0:
        return None
    ii, jj = np.nonzero(np.triu(d2 == best, k=1))
    cands = []
    for i, j in zip(ii.tolist(), jj.tolist()):
        a, b = h[i], h[j]
        if (a[1], a[0]) > (b[1], b[0]):
            a, b = b, a
        cands.append((int(a[1]), int(a[0]), int(b[1]), int(b[0])))
    y0, x0, y1, x1 = min(cands)
    return np.array([x0, y0], np.int64), np.array([x1, y1], np.int64), best


def _widest_perpendicular_chord(U, V):
    """윤곽 다각형을 길이 축에 수직인 직선으로 잘랐을 때 가장 긴 단면을 찾습니다(규칙 2, 3).

    U, V 는 윤곽점의 길이 축 방향·수직 방향 좌표에 길이 L 을 곱한 정수입니다(반올림 오차가 없습니다).
    단면 길이 v_max(u) - v_min(u) 는 이웃한 꼭짓점 위치 사이에서 일차식이라 꼭짓점의 u 에서만 재도 최댓값을
    놓치지 않습니다. 최댓값이 여러 꼭짓점에서 같으면 그 꼭짓점들의 U 평균(같은 위치에 꼭짓점이 둘이면 두 번
    셉니다)에 가장 가까운 곳, 그래도 같으면 U 가 작은 곳을 고릅니다.

    추가 명세 7장 코드는 모든 꼭짓점 위치 x 모든 변을 계산합니다. 여기서는 변마다 그 변이 걸치는(lo <= u <= hi)
    서로 다른 꼭짓점 위치만 계산합니다. 위치마다 만나는 변의 집합과 계산식(t, vv)이 글자 그대로 같아 결과가
    비트까지 같고, 계산량은 (변, 걸친 위치) 쌍의 수에 비례합니다.

    돌려주는 값: (단면 길이 x L, 고른 곳의 U, 그곳의 V 최솟값, V 최댓값)
    """
    n = U.size
    U2, V2 = np.roll(U, -1), np.roll(V, -1)
    uq, inv = np.unique(U, return_inverse=True)        # 서로 다른 위치(오름차순), 꼭짓점 -> 위치 번호
    inv = inv.reshape(-1)
    lo, hi = np.minimum(U, U2), np.maximum(U, U2)
    first_pos = np.searchsorted(uq, lo, "left")         # 변 i 는 uq[first_pos[i]:stop_pos[i]] 를 걸칩니다
    stop_pos = np.searchsorted(uq, hi, "right")
    cnt = (stop_pos - first_pos).astype(np.int64)       # 변마다 1 이상(자기 두 끝점의 위치가 들어 있습니다)
    dU = (U2 - U).astype(np.float64)
    dV = (V2 - V).astype(np.float64)
    safe = np.where(dU != 0.0, dU, 1.0)
    Uf, Vf = U.astype(np.float64), V.astype(np.float64)
    vmax = np.full(uq.size, -np.inf)
    vmin = np.full(uq.size, np.inf)
    ends = np.cumsum(cnt)
    s = 0
    while s < n:                                        # 변을 묶음으로 나눠 한 번에 쓰는 메모리를 묶습니다
        done = int(ends[s - 1]) if s else 0
        e = max(int(np.searchsorted(ends, done + _CHORD_CHUNK, "right")), s + 1)
        c = cnt[s:e]
        edge = np.repeat(np.arange(s, e), c)
        start = np.cumsum(c) - c
        pos = np.arange(int(c.sum())) - np.repeat(start, c) + np.repeat(first_pos[s:e], c)
        q = uq[pos].astype(np.float64)
        t = np.where(dU[edge] != 0.0, (q - Uf[edge]) / safe[edge], 0.0)
        vv = Vf[edge] + t * dV[edge]
        np.maximum.at(vmax, pos, vv)
        np.minimum.at(vmin, pos, vv)
        s = e
    vmax_v, vmin_v = vmax[inv], vmin[inv]               # 꼭짓점마다(7장 코드와 같은 동률 규칙을 쓰려고)
    width = vmax_v - vmin_v
    wmax = float(width.max())
    tied = np.nonzero(width >= wmax - 1e-9 * max(1.0, wmax))[0]
    centre = float(Uf[tied].mean())
    k = min(tied.tolist(), key=lambda i: (abs(float(Uf[i]) - centre), int(U[i])))
    return wmax, int(U[k]), float(vmin_v[k]), float(vmax_v[k])


def _measure_contour(cnt, s):
    """윤곽점 배열 하나(OpenCV findContours 결과, 영상 좌표)에서 SG 값과 그림용 좌표를 냅니다. s 는 mm_per_px(없으면 1)."""
    row = {key: float("nan") for key in SG_VALUE_KEYS}
    row["SG_draw"] = None
    pts = cnt.reshape(-1, 2).astype(np.int64)
    if len(pts) < 3:
        return row
    area = float(cv2.contourArea(cnt))            # 픽셀 중심을 잇는 다각형의 넓이
    perim = float(cv2.arcLength(cnt, True))       # 같은 다각형의 둘레
    cg = pts.mean(axis=0)                         # 윤곽점 좌표의 산술평균(논문의 CG)
    pair = _length_pair(cv2.convexHull(cnt).reshape(-1, 2))
    if pair is None or area <= 0.0 or perim <= 0.0:
        return row
    p0, p1, l2 = pair
    d = p1 - p0                                   # 길이 축 벡터(정수)
    rel = pts - p0
    U = rel[:, 0] * d[0] + rel[:, 1] * d[1]       # = u * L
    V = -rel[:, 0] * d[1] + rel[:, 1] * d[0]      # = v * L
    wL, u_star, v_lo, v_hi = _widest_perpendicular_chord(U, V)
    length = math.sqrt(l2)
    width = wL / length
    df = d.astype(np.float64)
    nf = np.array([-df[1], df[0]])                # 수직 벡터(길이 L)
    isec = p0 + (u_star / l2) * df                # 길이 선분과 폭 선분의 교점(논문의 IS)
    w0 = isec + (v_lo / l2) * nf
    w1 = isec + (v_hi / l2) * nf
    row.update({
        "SG_AS": area * s * s,
        "SG_PL": perim * s,
        "SG_L": length * s,
        "SG_W": width * s,
        "SG_LWR": length / width if width > 0.0 else float("nan"),
        "SG_CS": 4.0 * math.pi * area / (perim * perim),
        "SG_DS": float(np.hypot(*(isec - cg))) * s,
        # QA 그림용 좌표(픽셀). 결과표에는 내보내지 않습니다.
        "SG_draw": {
            "L": [p0.astype(float).tolist(), p1.astype(float).tolist()],
            "W": [w0.tolist(), w1.tolist()],
            "CG": cg.tolist(),
            "IS": isec.tolist(),
        },
    })
    return row
