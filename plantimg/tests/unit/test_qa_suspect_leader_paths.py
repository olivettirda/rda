"""QA 그림: 분리 의심 '?' 알약의 지시선 자리 찾기 보강(독립 검증 VQA-01, VQA-02, DOC-01, DOC-02).

VQA-01: 지시선 끝을 '알약 가운데에서 가장 가까운 깊은 점' 하나로만 정했습니다. 그 선이 다른 알약에 막히면 그 알약
        자리를 버렸습니다. 다른 깊은 점으로 가는 선은 막히지 않는 자리가 있었는데도 글자를 3/4 아래로 줄였습니다(사용자
        결정 QA-R3-3 과 어긋남. 검증 장면 denseB 의 666?, huge 의 805?).
        고친 뒤: 가장 가까운 깊은 점으로 자리가 없으면 깊은 점 여러 개로 다시 찾습니다. 알약 자리의 모든 선이 막힐 때만 그
        자리를 버립니다.
VQA-02: 지시선을 그은 뒤 다른 길(깨끗한 자리, 조각 안, VI-02, 예전 길)로 둔 '?' 알약이 그 지시선 위에 놓였습니다
        (씨앗 5070 장면의 '46?' 가 '39?' 의 지시선에 닿음). 고친 뒤: 정한 지시선은 뒤에 어느 길로 두는 알약에도 장애물입니다.
DOC-01, DOC-02: 모듈 설명과 도구 범례가 지시선 길이 제한과 '?' 알약 자리를 고르는 순서를 실제 코드와 같게 적습니다.

장면은 여기서 만듭니다(tools 와 검증 폴더의 장면 파일을 쓰지 않음).
"""

import math

import cv2
import numpy as np
import pytest
from scipy import ndimage as ndi
from scipy.spatial import cKDTree

from plantimg import qa
from plantimg.pipeline import separate_objects


def label_of(text):
    return int("".join(ch for ch in text if ch.isdigit()))


def style_of(labels):
    areas = np.bincount(labels.ravel())[1:]
    areas = areas[areas > 0]
    return qa.qa_style(labels.shape, 2.0 * math.sqrt(float(np.median(areas)) / math.pi))


def leader_numbers(style):
    """(흰 선, 검은 선, 전체 굵기, 굵기의 절반, 알약 사이 여유 gap, 윤곽 띠 바깥 너비 reach)."""
    white, black = qa._leader_widths(style)
    total = white + 2 * black
    gap = max(1, int(style["font_px"]) // 8)
    reach = style["outline_white"] // 2 + style["outline_black"]
    return white, black, total, total / 2.0, gap, reach


def segment(p0, p1):
    n = max(2, int(math.ceil(math.hypot(p1[0] - p0[0], p1[1] - p0[1]) / 0.5)) + 1)
    t = np.linspace(0.0, 1.0, n)
    return np.column_stack([p0[0] + (p1[0] - p0[0]) * t, p0[1] + (p1[1] - p0[1]) * t])


def rect_gap(pts, rect):
    x, y, w, h = (float(v) for v in rect[:4])
    dx = np.maximum(0.0, np.maximum(x - pts[..., 0], pts[..., 0] - (x + w)))
    dy = np.maximum(0.0, np.maximum(y - pts[..., 1], pts[..., 1] - (y + h)))
    return np.hypot(dx, dy)


def leader_mask(shape, leader):
    """지시선이 덮는 픽셀(흰 선 + 양쪽 바깥 검은 선 굵기의 선분. test_qa_suspect_wedge.py 와 같은 정의).

    돌려주는 값: (창 왼쪽 위 (ox, oy), 창 마스크). 큰 장면에서 빨리 보려고 선 둘레 창만 만듭니다.
    """
    _, (x0, y0, x1, y1), white, black = leader
    t = int(white) + 2 * int(black)
    ox, oy = max(0, min(x0, x1) - t - 2), max(0, min(y0, y1) - t - 2)
    ex, ey = min(shape[1], max(x0, x1) + t + 3), min(shape[0], max(y0, y1) + t + 3)
    m = np.zeros((ey - oy, ex - ox), np.uint8)
    cv2.line(m, (int(x0) - ox, int(y0) - oy), (int(x1) - ox, int(y1) - oy), 1, t, cv2.LINE_8)
    return (ox, oy), m > 0


def mask_hits_rect(lm, rect):
    (ox, oy), m = lm
    x, y, w, h = (int(v) for v in rect[:4])
    ax0, ay0 = max(x, ox), max(y, oy)
    ax1, ay1 = min(x + w, ox + m.shape[1]), min(y + h, oy + m.shape[0])
    return ax0 < ax1 and ay0 < ay1 and bool(m[ay0 - oy:ay1 - oy, ax0 - ox:ax1 - ox].any())


def masks_touch(a, b):
    (ax, ay), ma = a
    (bx, by), mb = b
    x0, y0 = max(ax, bx), max(ay, by)
    x1, y1 = min(ax + ma.shape[1], bx + mb.shape[1]), min(ay + ma.shape[0], by + mb.shape[0])
    if x0 >= x1 or y0 >= y1:
        return False
    return bool((ma[y0 - ay:y1 - ay, x0 - ax:x1 - ax] & mb[y0 - by:y1 - by, x0 - bx:x1 - bx]).any())


def check_pills_and_leaders(labels, info, style):
    """알약끼리 겹치지 않고, 지시선은 제 알약 말고 어떤 알약과도 닿지 않으며(픽셀 마스크와 연속 좌표 둘 다),
    지시선끼리도 닿지 않고, 지시선 끝은 제 조각 안입니다."""
    H, W = labels.shape
    pills = info["pills"]
    R = np.array([p[1][:4] for p in pills], np.int64)
    assert (R[:, 0] >= 0).all() and (R[:, 1] >= 0).all()
    assert (R[:, 0] + R[:, 2] <= W).all() and (R[:, 1] + R[:, 3] <= H).all()
    ox = (R[:, None, 0] < R[None, :, 0] + R[None, :, 2]) & (R[None, :, 0] < R[:, None, 0] + R[:, None, 2])
    oy = (R[:, None, 1] < R[None, :, 1] + R[None, :, 3]) & (R[None, :, 1] < R[:, None, 1] + R[:, None, 3])
    both = ox & oy
    np.fill_diagonal(both, False)
    assert not both.any(), [(pills[i], pills[j]) for i, j in zip(*np.nonzero(both))][:3]
    assert info["pills_unplaced"] == []
    _, _, total, half, gap, _ = leader_numbers(style)
    lines = {}
    for ld in info["leaders"]:
        text, (x0, y0, x1, y1), white, black = ld
        assert labels[y1, x1] == label_of(text), ld
        lm = leader_mask(labels.shape, ld)
        pts = segment((x0 + 0.5, y0 + 0.5), (x1 + 0.5, y1 + 0.5))
        lines[text] = lm
        (mx, my), m = lm
        for t2, (x, y, w, h, f), _ in pills:
            if t2 == text or x > mx + m.shape[1] + 8 or x + w < mx - 8 or y > my + m.shape[0] + 8 or y + h < my - 8:
                continue
            assert not mask_hits_rect(lm, (x, y, w, h)), ("지시선이 다른 알약에 닿음", text, t2)
            # 정수로 적은 끝점이라 0.5 px 둘레 오차를 둡니다(코드의 문턱은 굵기의 절반 + gap).
            assert float(rect_gap(pts, (x, y, w, h)).min()) > half + gap - 1.5, ("지시선이 다른 알약에 가까움", text, t2)
    for text, lm in lines.items():
        for t2, lm2 in lines.items():
            if t2 != text:
                assert not masks_touch(lm, lm2), (text, t2)


# ---------------------------------------------------------------------------
# VQA-01 (1) 작은 합성 장면: 가장 가까운 깊은 점으로 가는 선이 놓은 알약에 막힘
# ---------------------------------------------------------------------------

def pocket_scene():
    """조각(1, 원 반지름 30) 둘레를 이웃 물체(2, 고리)가 감싸고, 왼쪽에만 알약이 들어갈 빈 배경(주머니)이 있습니다.

    주머니에 둔 알약 가운데에서 가장 가까운 깊은 점은 조각의 왼쪽 가운데입니다. 그 길목(조각 바로 왼쪽)에 놓은 알약
    (2 × 6 px, 이웃 물체의 알약 끝이라고 봄)을 두면 가장 가까운 깊은 점으로 가는 선은 모두 막히고, 조각의 위쪽 깊은 점으로
    비스듬히 가는 선만 막히지 않습니다.
    """
    H, W = 400, 400
    yy, xx = np.mgrid[0:H, 0:W]
    d = np.hypot(xx + 0.5 - 200.0, yy + 0.5 - 200.0)
    lab = np.zeros((H, W), np.int32)
    lab[d <= 30.0] = 1
    lab[(d >= 34.0) & (d <= 120.0)] = 2
    lab[(xx >= 120) & (xx < 172) & (yy >= 184) & (yy < 216) & (lab == 2)] = 0
    return lab


def leader_spot(lab, obstacles):
    style = qa.qa_style(lab.shape, 60.0)
    text = "1?"
    s = qa._suspect_min_font(lab.shape, text, style["font_px"])
    _, _, _, _, gap, reach = leader_numbers(style)
    w, h, _ = qa._pill_size(text, s)
    index = qa._RectIndex(2 * h + 2 * gap)
    for r in obstacles:
        index.add(r)
    ys, xs = np.nonzero(lab == 1)
    it = {"text": text, "k": 1, "bbox": (int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max()))}
    inner = (int(style["outline_white"]) + 1) // 2
    got = qa._leader_spot(lab, it, s, index, gap, None, reach, style, [], inner)
    return got, style, s, (w, h)


def test_막는_알약이_없으면_가장_가까운_깊은_점으로_선을_긋는다():
    lab = pocket_scene()
    got, style, s, (w, h) = leader_spot(lab, [])
    assert got is not None
    rect, ld = got
    assert rect[2:] == (w, h, s)
    x, y = rect[:2]
    # 가장 가까운 깊은 점: 알약 가운데와 거의 같은 높이(조각의 왼쪽 가운데)
    assert abs(ld["end"][1] - (y + h / 2.0)) <= 2.0, ld


def test_가장_가까운_깊은_점으로_가는_선이_막혀도_다른_깊은_점으로_3_4_크기_자리를_찾는다():
    lab = pocket_scene()
    obstacle = (167, 197, 2, 6)
    got, style, s, (w, h) = leader_spot(lab, [obstacle])
    # 고치기 전에는 None 이었습니다(가장 가까운 깊은 점 하나만 봄) → _suspect_place 가 글자를 줄였습니다.
    assert got is not None, "3/4 크기 + 지시선 자리가 있는데 찾지 못했습니다"
    rect, ld = got
    x, y, rw, rh, f = rect
    assert (rw, rh, f) == (w, h, s)
    _, _, total, half, gap, reach = leader_numbers(style)
    # 알약: 물체에서 reach + gap + 1 이상 떨어지고, 막는 알약과 gap 넘게 떨어짐
    dist_obj = ndi.distance_transform_edt(lab == 0)
    assert float(dist_obj[y:y + h, x:x + w].min()) >= reach + gap + 1
    assert not qa._rects_overlap((x - gap, y - gap, w + 2 * gap, h + 2 * gap), obstacle)
    # 지시선: 알약 가장자리에서 시작해 조각 안 깊은 점에서 끝나고, 막는 알약에서 굵기의 절반 + gap 넘게 떨어짐
    p0, p1 = ld["start"], ld["end"]
    assert lab[int(p1[1]), int(p1[0])] == 1
    on_edge = min(abs(p0[0] - x), abs(p0[0] - (x + w)), abs(p0[1] - y), abs(p0[1] - (y + h))) <= 1e-6
    assert on_edge and x - 1e-6 <= p0[0] <= x + w + 1e-6 and y - 1e-6 <= p0[1] <= y + h + 1e-6, (p0, rect)
    pts = segment(p0, p1)
    assert float(rect_gap(pts, obstacle).min()) > half + gap
    # 알약 가장자리에서 조각에 닿을 때까지의 길이 ≤ PILL_MOVE_MAX × 알약 높이
    inside = lab[np.floor(pts[:, 1]).astype(int), np.floor(pts[:, 0]).astype(int)] == 1
    out_len = np.argmax(inside) * math.hypot(p1[0] - p0[0], p1[1] - p0[1]) / (len(pts) - 1)
    assert out_len <= qa.PILL_MOVE_MAX * h + 1e-6
    # 막힌 가운데 길이 아니라 조각의 위쪽 깊은 점으로 비스듬히 갑니다.
    assert p1[1] < 200.0 - 5.0, p1


# ---------------------------------------------------------------------------
# VQA-01 (2) 빽빽한 장면: 줄인 '?' 알약마다 같은 규칙의 3/4 자리가 정말 없는지 따로 찾아봄
# ---------------------------------------------------------------------------

def clump_grid_scene(H=1500, W=2000, R0=30.0, seed=1):
    """세 알 덩어리를 4.4 R0 간격 격자로 놓은 빽빽한 장면(검증의 stress 장면을 줄인 것). 고치기 전 판은 '?' 알약 34 개를
    3/4 아래로 줄였습니다(실행 확인)."""
    rng = np.random.default_rng(seed)
    mask = np.zeros((H, W), bool)
    sp = 4.4 * R0
    for cy in np.arange(3 * R0, H - 3 * R0, sp):
        for cx in np.arange(3 * R0, W - 3 * R0, sp):
            base = rng.uniform(0, 360)
            d = 2 * R0 - 3
            x0, y0 = int(cx - 2.5 * R0), int(cy - 2.5 * R0)
            yy, xx = np.mgrid[y0:y0 + int(5 * R0), x0:x0 + int(5 * R0)]
            part = np.zeros(yy.shape, bool)
            for q in range(3):
                t = math.radians(base + 120 * q)
                px, py = cx + d / math.sqrt(3) * math.cos(t), cy + d / math.sqrt(3) * math.sin(t)
                part |= (xx + 0.5 - px) ** 2 + (yy + 0.5 - py) ** 2 <= R0 * R0
            mask[y0:y0 + part.shape[0], x0:x0 + part.shape[1]] |= ndi.binary_fill_holes(part)
    r = separate_objects(mask, "종자", {"split": True})
    labels = r["labels"]
    rgb = np.full(labels.shape + (3,), (18, 22, 30), np.uint8)
    rgb[labels > 0] = (205, 180, 120)
    return rgb, labels, r


def grid_leader_spot_exists(labels, info, style, text):
    """'?' 알약 text 를 3/4 크기로, 지금 판과 같은 격자(알약 높이 // 4, 같은 창 원점) 위 자리에 두고 조각 안 깊은 점
    어느 것으로든 지시선을 그을 수 있는가를 따로 찾아봅니다(문턱은 _leader_spot 과 같고 여유를 조금 더 둠).

    장애물은 그림의 최종 알약·지시선 전부입니다(그 알약을 둘 때보다 많음 = 더 엄격). 그래서 여기서 자리가 있으면
    _leader_spot 도 그때 자리를 찾았어야 합니다.
    """
    H, W = labels.shape
    k = label_of(text)
    target = max(qa.MIN_FONT_PX, int(math.ceil(qa.SUSPECT_MIN_FONT_RATIO * style["font_px"])))
    w, h, _ = qa._pill_size(text, target)
    _, _, total, half, gap, reach = leader_numbers(style)
    inner = (int(style["outline_white"]) + 1) // 2
    cap = qa.PILL_MOVE_MAX * h
    clear = reach + gap + 1
    ys, xs = np.nonzero(labels == k)
    m = int(math.ceil(cap)) + w + h + total + reach + gap + 8
    x0, y0 = max(0, int(xs.min()) - m), max(0, int(ys.min()) - m)
    x1, y1 = min(W, int(xs.max()) + 1 + m), min(H, int(ys.max()) + 1 + m)
    sub = labels[y0:y1, x0:x1]
    hc, wc = sub.shape
    own = sub == k
    # 알약 자리: 사각형 안 모든 픽셀이 물체에서 clear 이상(픽셀 가운데 사이 유클리드 거리)
    dist_obj = ndi.distance_transform_edt(sub == 0).astype(np.float32)
    rect_min = cv2.erode(dist_obj, np.ones((h, w), np.uint8), anchor=(0, 0), borderType=cv2.BORDER_CONSTANT,
                         borderValue=0)[:hc - h + 1, :wc - w + 1]
    step = max(1, h // 4)
    py, px = np.nonzero(rect_min >= clear)
    keep = (py % step == 0) & (px % step == 0)
    px, py = px[keep] + x0, py[keep] + y0
    others = np.array([p[1][:4] for p in info["pills"] if p[0] != text], float)
    near = ((others[:, 0] < x1 + 50) & (others[:, 0] + others[:, 2] > x0 - 50)
            & (others[:, 1] < y1 + 50) & (others[:, 1] + others[:, 3] > y0 - 50))
    others = others[near]
    lpts = [segment((a + 0.5, b + 0.5), (c + 0.5, d + 0.5)) for t, (a, b, c, d), _, _ in info["leaders"] if t != text]
    lpts = np.concatenate(lpts) if lpts else np.zeros((0, 2))
    lpts = lpts[(lpts[:, 0] > x0 - 50) & (lpts[:, 0] < x1 + 50) & (lpts[:, 1] > y0 - 50) & (lpts[:, 1] < y1 + 50)]
    tree = cKDTree(lpts) if len(lpts) else None
    g = gap + 1
    ok = np.ones(px.shape, bool)
    for ox_, oy_, ow, oh in others:                      # 다른 알약과 (gap + 1) px 넘게 떨어짐
        ok &= ~((px - g < ox_ + ow) & (ox_ < px + w + g) & (py - g < oy_ + oh) & (oy_ < py + h + g))
    if len(lpts) and ok.any():                           # 다른 지시선이 이 알약에서 굵기의 절반 + gap + 0.5 넘게 떨어짐
        i = np.flatnonzero(ok)
        dx = np.maximum(0.0, np.maximum(px[i, None] - lpts[None, :, 0], lpts[None, :, 0] - (px[i, None] + w)))
        dy = np.maximum(0.0, np.maximum(py[i, None] - lpts[None, :, 1], lpts[None, :, 1] - (py[i, None] + h)))
        ok[i] = np.hypot(dx, dy).min(axis=1) > half + gap + 0.5
    if not ok.any():
        return None
    free = np.column_stack([px[ok], py[ok]]).astype(float)
    depth = ndi.distance_transform_edt(own)
    d_in = inner + math.ceil(half) + 1
    ty, tx = np.nonzero(own & (depth >= min(d_in, float(depth.max())) - 1e-3))
    T = np.column_stack([tx + 0.5 + x0, ty + 0.5 + y0])
    bound = cap + 2.0 * float(depth.max()) + total + 4
    ci = np.repeat(np.arange(len(free)), len(T))
    ti = np.tile(np.arange(len(T)), len(free))
    C = free[ci] + [w / 2.0, h / 2.0]
    Tp = T[ti]
    v = Tp - C
    with np.errstate(divide="ignore"):
        ts = np.minimum(np.where(v[:, 0] != 0, (w / 2.0) / np.abs(v[:, 0]), np.inf),
                        np.where(v[:, 1] != 0, (h / 2.0) / np.abs(v[:, 1]), np.inf))
    S = C + ts[:, None] * v
    L = np.hypot(*(Tp - S).T)
    sel = L <= bound - 1.0
    ci, S, Tp, L = ci[sel], S[sel], Tp[sel], L[sel]
    for a in range(0, len(L), 1024):
        s_, t_, l_ = S[a:a + 1024], Tp[a:a + 1024], L[a:a + 1024]
        n = int(math.ceil(float(l_.max()) / 0.5)) + 1
        t = np.linspace(0.0, 1.0, n)
        P = s_[:, None, :] + (t_ - s_)[:, None, :] * t[None, :, None]
        ix = np.clip(np.floor(P[..., 0]).astype(int), 0, W - 1)
        iy = np.clip(np.floor(P[..., 1]).astype(int), 0, H - 1)
        inside = labels[iy, ix] == k
        out_len = np.argmax(inside, axis=1) * l_ / (n - 1)
        ok = inside.any(axis=1) & (out_len <= cap - 1.0)
        thr = half + gap + 0.5
        lo, hi = P.reshape(-1, 2).min(axis=0) - thr - 1, P.reshape(-1, 2).max(axis=0) + thr + 1
        for o in others:
            if o[0] > hi[0] or o[0] + o[2] < lo[0] or o[1] > hi[1] or o[1] + o[3] < lo[1]:
                continue
            i = np.flatnonzero(ok)
            if i.size == 0:
                break
            ok[i] = rect_gap(P[i], o).min(axis=1) > thr
        if tree is not None and ok.any():
            dd, _ = tree.query(P[ok].reshape(-1, 2))
            ok[np.flatnonzero(ok)] = dd.reshape(-1, n).min(axis=1) > total + gap + 0.5
        if ok.any():
            i = int(np.flatnonzero(ok)[0])
            return tuple(int(v) for v in free[ci[a + i]]), tuple(s_[i]), tuple(t_[i])
    return None


@pytest.fixture(scope="module")
def dense():
    rgb, labels, r = clump_grid_scene()
    info = {}
    draw = qa.draw_qa(rgb, labels, flags=r["objects"], excluded=r["excluded"], info=info)
    return labels, r, info, style_of(labels), draw


def test_빽빽한_장면에서_줄인_물음표_알약에는_같은_규칙의_3_4_자리가_정말_없다(dense):
    labels, r, info, style, _ = dense
    target = max(qa.MIN_FONT_PX, int(math.ceil(qa.SUSPECT_MIN_FONT_RATIO * style["font_px"])))
    assert target > qa.MIN_FONT_PX                     # 이 장면은 3/4 크기가 11 px 보다 커서 줄였는지 셀 수 있음
    shrunk = [p for p in info["pills"] if p[2] == "suspect" and p[1][4] < target]
    assert info["suspect_shrunk"] == len(shrunk)
    has_spot = []
    for text, rect, _ in shrunk:
        spot = grid_leader_spot_exists(labels, info, style, text)
        if spot is not None:
            has_spot.append((text, rect, spot))
    assert has_spot == [], "3/4 크기 + 지시선 자리가 있는데 줄인 '?' 알약: %r" % (has_spot[:5],)


def test_빽빽한_장면에서도_알약_겹침_없음_지시선은_다른_알약에_닿지_않음(dense):
    labels, r, info, style, _ = dense
    check_pills_and_leaders(labels, info, style)
    assert info["pills_leader"] == len(info["leaders"]) > 0


# ---------------------------------------------------------------------------
# VQA-02 지시선을 그은 뒤 다른 길로 둔 '?' 알약
# ---------------------------------------------------------------------------

def random_clump_scene(seed=5070, H=800, W=1100):
    """무작위 세 알·네 알 덩어리(검증 repro_leader_pill.py 와 같은 만들기). 씨앗 5070 에서 고치기 전 판은 '46?' 알약을
    '39?' 의 지시선 위에 두었습니다(실행 확인)."""
    rng = np.random.default_rng(seed)
    R0 = rng.uniform(14, 40)
    mask = np.zeros((H, W), bool)
    yy, xx = np.mgrid[0:H, 0:W]
    cents = []
    for _ in range(int(H * W / (R0 * R0 * 40))):
        cx, cy = rng.uniform(2 * R0, W - 2 * R0), rng.uniform(2 * R0, H - 2 * R0)
        if any(math.hypot(cx - a, cy - b) < 4.6 * R0 for a, b in cents):
            continue
        cents.append((cx, cy))
        n = int(rng.choice([3, 3, 4]))
        base = rng.uniform(0, 360)
        d = 2 * R0 - rng.uniform(2, 0.2 * R0)
        part = np.zeros((H, W), bool)
        if n == 3:
            pts = [(cx + d / math.sqrt(3) * math.cos(math.radians(base + 120 * q)),
                    cy + d / math.sqrt(3) * math.sin(math.radians(base + 120 * q))) for q in range(3)]
        else:
            pts = [(cx + d / math.sqrt(2) * math.cos(math.radians(base + 45 + 90 * q)),
                    cy + d / math.sqrt(2) * math.sin(math.radians(base + 45 + 90 * q))) for q in range(4)]
        for px, py in pts:
            part |= (xx + 0.5 - px) ** 2 + (yy + 0.5 - py) ** 2 <= (R0 * rng.uniform(0.9, 1.1)) ** 2
        mask |= ndi.binary_fill_holes(part)
    r = separate_objects(mask, "종자", {"split": True})
    labels = r["labels"]
    rgb = np.full((H, W, 3), (18, 22, 30), np.uint8)
    rgb[labels > 0] = (205, 180, 120)
    return rgb, labels, r


def test_지시선을_그은_뒤_다른_길로_둔_물음표_알약은_그_지시선에_닿지_않는다():
    rgb, labels, r = random_clump_scene()
    info = {}
    qa.draw_qa(rgb, labels, flags=r["objects"], excluded=r["excluded"], info=info)
    assert len(info["leaders"]) > 0
    check_pills_and_leaders(labels, info, style_of(labels))


def test_정한_지시선은_알약_색인에서_장애물이다():
    """_RectIndex.add_line 으로 넣은 지시선은 hits 가 굵기의 절반 + gap 안의 알약 자리를 막습니다(VQA-02)."""
    index = qa._RectIndex(40)
    pts = segment((10.0, 50.0), (110.0, 50.0))
    assert not index.hits((40, 52, 20, 10), 2)
    index.add_line(pts, 2.0)
    assert index.hits((40, 52, 20, 10), 2)            # 선 위(거리 2)
    assert index.hits((40, 54, 20, 10), 2)            # 거리 4 = 절반 + gap → 막힘(지시선 검사와 같은 부등호)
    assert not index.hits((40, 55, 20, 10), 2)        # 거리 5
    assert not index.hits((120, 40, 20, 20), 2)       # 선 끝 너머(거리 10)
    spot = qa._free_spot_anywhere((100, 140), (20, 10), (40, 40, 60, 60), index, 2, None, 4)
    assert spot is not None
    assert float(rect_gap(pts, (spot[0], spot[1], 20, 10)).min()) > 4.0


# ---------------------------------------------------------------------------
# DOC-01, DOC-02 설명 문구
# ---------------------------------------------------------------------------

def test_모듈_설명의_지시선_길이는_조각에_닿을_때까지의_길이다():
    doc = " ".join(qa.__doc__.split())
    assert "지시선의 알약 밖 길이는" not in doc
    assert "알약 가장자리에서 조각에 닿을 때까지의 길이는 알약 높이의 _LEADER_MAX(= PILL_MOVE_MAX) 배 이하" in doc


def test_물음표_알약_자리_순서가_설명과_범례에서_실제_순서와_같다():
    """실제 순서: 물체 안(첫 자리) → 제 물체 곁의 깨끗한 자리 → 빈 배경 + 지시선 → 줄이기(검증 DOC-02)."""
    import importlib.util
    import os

    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    spec = importlib.util.spec_from_file_location("phase3_qa_leader_paths", os.path.join(root, "tools", "phase3_qa.py"))
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    (line,) = [x for x in tool.legend_lines() if "번호 옆 '%s'" % qa.SUSPECT_MARK in x]
    order = ["물체 안에 들어가면 물체 안에", "분리선과 이웃 낟알을 가리지 않는", "가까운 빈 배경", "제 물체 안까지"]
    where = [line.find(p) for p in order]
    assert all(i >= 0 for i in where) and where == sorted(where), (line, where)
    line.encode("cp949")
    for doc in (qa.__doc__, qa.draw_qa.__doc__, tool.__doc__):
        flat = " ".join(doc.split())
        a, b = flat.find("깨끗한 자리"), flat.find("지시선")
        assert 0 <= a < b, flat[:200]
