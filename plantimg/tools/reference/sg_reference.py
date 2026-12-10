"""SmartGrain 방식 종자 형태 계측의 참조 구현.

근거: Tanabata 등 (2012) Plant Physiology 160:1871-1880 의 'Algorithm for Image Processing and
Measurement of Seed Shape Parameters' 절에 적힌 정의와 수식. 논문에 공개된 내용만으로 새로 쓴 것이며
SmartGrain 실행 파일을 분석해 얻은 것은 쓰지 않았다.

기존 measure_objects(ImageJ 정의)를 바꾸지 않는다. 같은 물체에 SG_ 로 시작하는 값을 더하는 용도다.
좌표는 OpenCV 방식(정수 좌표 = 픽셀 중심)이다.
"""
from __future__ import annotations

import math

import cv2
import numpy as np
from scipy import ndimage as ndi

__all__ = ["remove_thin_parts", "measure_objects_sg", "SG_VALUE_KEYS"]

# 결과표에 내보내는 값(길이는 mm_per_px 를 주면 mm, 넓이는 mm^2, 비율은 단위 없음)
SG_VALUE_KEYS = ("SG_AS", "SG_PL", "SG_L", "SG_W", "SG_LWR", "SG_CS", "SG_DS")


def remove_thin_parts(mask: np.ndarray, iterations: int = 0, kernel: str = "rect") -> np.ndarray:
    """까락·지경처럼 가는 부분을 지운다(침식 뒤 팽창). 논문 3단계(cvErode -> cvDilate)에 해당한다.

    iterations  세기 N. 0 이면 아무것도 하지 않는다. 폭이 2N + 1 픽셀에 못 미치는 부분이 사라진다.
    kernel      "rect": 3x3 정사각형 요소로 N 회 침식, N 회 팽창(OpenCV 함수의 기본 요소).
                "disk": 지름 2N + 1 픽셀의 원형 요소로 1 회 침식, 1 회 팽창(낟알이 놓인 방향의 영향이 작다).
    가는 부분뿐 아니라 뾰족한 끝도 조금 깎인다. 입력은 바꾸지 않고 새 bool 배열을 돌려준다.
    """
    m = np.asarray(mask).astype(bool)
    n = int(iterations)
    if n < 0:
        raise ValueError("iterations 는 0 이상이어야 합니다")
    if kernel not in ("rect", "disk"):
        raise ValueError("kernel 은 'rect' 또는 'disk' 입니다")
    if n == 0:
        return m.copy()
    src = m.astype(np.uint8)
    if kernel == "rect":
        k = np.ones((3, 3), np.uint8)
        return cv2.dilate(cv2.erode(src, k, iterations=n), k, iterations=n).astype(bool)
    yy, xx = np.ogrid[-n:n + 1, -n:n + 1]
    k = (xx * xx + yy * yy <= n * n + n).astype(np.uint8)   # 지름 2N + 1 의 원판(라이브러리 판과 무관하게 같은 모양)
    return cv2.dilate(cv2.erode(src, k), k).astype(bool)


def _length_pair(hull: np.ndarray):
    """볼록껍질 꼭짓점 가운데 가장 먼 두 점. 같은 길이의 쌍이 여럿이면 (y, x) 사전순으로 가장 앞선 쌍.

    윤곽 위 두 점 사이 최대 거리는 항상 볼록껍질 꼭짓점 사이에서 나오므로 껍질만 보면 된다.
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


def _widest_perpendicular_chord(U: np.ndarray, V: np.ndarray):
    """윤곽 다각형을 길이 축에 수직인 직선으로 잘랐을 때 가장 긴 단면.

    U, V 는 길이 축 방향·수직 방향 좌표에 길이 L 을 곱한 정수(반올림 오차가 없다).
    단면 길이 v_max(u) - v_min(u) 는 이웃한 꼭짓점 위치 사이에서 일차식이라
    꼭짓점의 u 에서만 재도 최댓값을 놓치지 않는다.
    최댓값이 여러 위치에서 같으면 그 위치들의 평균에 가장 가까운 곳(그래도 같으면 U 가 작은 쪽)을 고른다.
    돌려주는 값: (단면 길이 x L, U*, V_min, V_max)
    """
    n = U.size
    U2, V2 = np.roll(U, -1), np.roll(V, -1)
    lo, hi = np.minimum(U, U2), np.maximum(U, U2)
    dU = (U2 - U).astype(np.float64)
    dV = (V2 - V).astype(np.float64)
    safe = np.where(dU != 0.0, dU, 1.0)
    Uf, Vf = U.astype(np.float64), V.astype(np.float64)
    vmax = np.empty(n)
    vmin = np.empty(n)
    step = max(1, 2_000_000 // n)
    for s in range(0, n, step):
        q = U[s:s + step, None]
        hit = (lo[None, :] <= q) & (q <= hi[None, :])
        t = np.where(dU[None, :] != 0.0, (q.astype(np.float64) - Uf[None, :]) / safe[None, :], 0.0)
        vv = Vf[None, :] + t * dV[None, :]
        vmax[s:s + step] = np.where(hit, vv, -np.inf).max(axis=1)
        vmin[s:s + step] = np.where(hit, vv, np.inf).min(axis=1)
    width = vmax - vmin
    wmax = float(width.max())
    tied = np.nonzero(width >= wmax - 1e-9 * max(1.0, wmax))[0]
    centre = float(Uf[tied].mean())
    k = min(tied.tolist(), key=lambda i: (abs(float(Uf[i]) - centre), int(U[i])))
    return wmax, int(U[k]), float(vmin[k]), float(vmax[k])


def _measure_contour(cnt: np.ndarray, s: float) -> dict:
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
        # QA 그림용 좌표(픽셀). 결과표에는 내보내지 않는다.
        "SG_draw": {
            "L": [p0.astype(float).tolist(), p1.astype(float).tolist()],
            "W": [w0.tolist(), w1.tolist()],
            "CG": cg.tolist(),
            "IS": isec.tolist(),
        },
    })
    return row


def measure_objects_sg(mask: np.ndarray, mm_per_px: float | None = None, labels: np.ndarray | None = None) -> list[dict]:
    """물체마다 SmartGrain 방식 값을 잰다.

    mask    이진 마스크. 물체는 8-연결로 묶고 cv2.connectedComponents 의 번호 순서로 돌려준다.
    labels  정수 라벨 영상(0 = 배경)을 주면 mask 대신 그 번호대로 잰다(split_touching 결과 등).
    돌려주는 dict 의 키
      label   물체 번호(1부터)
      SG_AS   넓이: 윤곽(픽셀 중심) 다각형의 넓이. 물체 안의 구멍은 채워서 센다
      SG_PL   둘레: 같은 다각형의 둘레
      SG_L    길이: 윤곽 위 두 점 사이 최대 거리
      SG_W    폭: 길이 축에 수직인 단면 가운데 가장 긴 것
      SG_LWR  장폭비 = SG_L / SG_W
      SG_CS   원형도 = 4 pi SG_AS / SG_PL^2
      SG_DS   길이·폭 선분의 교점(IS)과 윤곽점 평균(CG) 사이 거리
      SG_draw QA 그림용 좌표(픽셀): L, W 의 양 끝점, CG, IS
    잴 수 없는 물체(한 픽셀, 한 줄짜리)는 값이 NaN 이다.
    """
    if labels is None:
        m = np.asarray(mask).astype(bool)
        _, lab = cv2.connectedComponents(m.astype(np.uint8), connectivity=8)
    else:
        lab = np.asarray(labels)
    s = 1.0 if mm_per_px is None else float(mm_per_px)
    out: list[dict] = []
    for k, sl in enumerate(ndi.find_objects(lab), start=1):
        if sl is None:
            continue
        crop = np.pad((lab[sl] == k).astype(np.uint8), 1)      # 테두리 1픽셀을 비워 윤곽 추적이 잘리지 않게 한다
        cnts, _ = cv2.findContours(crop, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
        cnt = max(cnts, key=cv2.contourArea) + np.array([sl[1].start - 1, sl[0].start - 1], np.int32)
        row = {"label": k}
        row.update(_measure_contour(cnt, s))
        out.append(row)
    return out
