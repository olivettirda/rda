"""QA 그림: 쐐기 조각 '?' 알약의 크기·자리(독립 확인 VR-03, 사용자 결정 QA-R3-3).

QA-R3-3(사용자 결정): '?' 알약을 그 그림의 번호 알약 글자 크기의 3/4 이상으로 합니다. 정말 자리가 없을 때만 줄이고,
줄인 수는 info 에 셉니다.
VR-03: 직전 재수정(VI-02)은 자리(제 조각 위·곁, 알약 가운데에서 가장 가까운 물체가 제 조각)를 먼저 지키고 크기를
줄였습니다. 그 결과 알약이 쐐기 조각과 이웃 낟알 사이의 분리선(약 1/4)과 꼭짓점, 이웃 낟알을 가렸고(71f02ef 는 0),
큰 사진에서는 3/4 크기에 못 미쳤습니다.

이 시험이 보는 목표(plantimg/qa.py 기본 방식, 고친 뒤)
(a) 어느 물체의 '?' 인지 바로 알 수 있습니다: 알약 가운데에서 가장 가까운 물체가 제 조각이거나, 알약 가장자리에서
    제 조각 안 한 점까지 지시선(info['leaders'])이 있습니다.
(b) 글자 크기 ≥ 번호 글자의 3/4(올림). 이 장면들에서는 자리가 있으므로 줄인 '?' 알약이 없습니다
    (info['suspect_shrunk'] == 0).
(c) 쐐기 조각의 분리선·꼭짓점과 이웃 낟알을 거의 가리지 않습니다.
    - 알약 사각형은 이웃 물체 픽셀과 꼭짓점 픽셀을 하나도 덮지 않고, 분리선 픽셀은 5 % 이하만 덮습니다.
    - 알약 + 지시선(흰 선 + 바깥 검은 선 굵기)이 덮는 분리선은 10 % 이하, 이웃 물체 픽셀은 조각 넓이의 5 % 이하입니다.
    (고치기 전 a3d1889: 분리선 약 25 %, 이웃 물체 픽셀은 조각 넓이의 절반 가까이.)
(d) 알약끼리 겹침 0, 못 놓음 0, 사진 밖 0. 지시선은 다른 알약·지시선과 닿지 않습니다. 다른 물체의 번호 알약은 물체
    안 첫 자리 그대로입니다.

용어(검증 도구 splitline_cover.py 와 같은 정의)
- 분리선 픽셀: 조각 픽셀 가운데 다른 물체 픽셀과 3 px 안(유클리드)에 있는 것.
- 꼭짓점 픽셀: 조각 픽셀 가운데 서로 다른 이웃 물체 둘 이상이 4 px 안에 있는 것(세 낟알 사이 쐐기의 뾰족한 끝).

장면은 tools 없이 여기서 만듭니다: 1200 dpi 크기(원 반지름 74 px)와 600 dpi 크기(40 px)의 세 원 덩어리를
separate_objects(종자, 분리 켬)로 나눈 것(test_qa_suspect_place.py 와 같은 만들기). 가운데 쐐기 조각이 분리 의심입니다.
"""

import math

import cv2
import numpy as np
import pytest
from scipy import ndimage as ndi

from plantimg import qa
from plantimg.pipeline import separate_objects
from plantimg.qa import SUSPECT_FLAG, draw_qa, qa_style


def clump_scene(radius, scale, n_clumps=3, seed=5):
    """낱알(타원) 7개 + 세 원 덩어리 n_clumps 개. scale 은 1200 dpi 장면(1100 × 1700) 대비 크기 비율."""
    H, W = int(round(1100 * scale)), int(round(1700 * scale))
    rng = np.random.default_rng(seed)
    mask = np.zeros((H, W), bool)
    yy, xx = np.mgrid[0:H, 0:W]
    for (cx, cy, ang) in [(200, 200, 10), (520, 180, 80), (850, 210, 35), (1200, 190, 150), (1500, 230, 60),
                          (230, 900, 120), (1450, 900, 20)]:
        m = np.zeros((H, W), np.uint8)
        cv2.ellipse(m, (int(cx * scale), int(cy * scale)), (int(120 * scale), int(68 * scale)), ang, 0, 360, 1, -1)
        mask |= m > 0
    for i in range(n_clumps):
        cx, cy = (450 + i * 400) * scale, (620 + (i % 2) * 60) * scale
        d = 2 * radius - 3
        base = rng.uniform(0, 360)
        part = np.zeros((H, W), bool)
        for q in range(3):
            t = math.radians(base + 120 * q)
            px, py = cx + d / math.sqrt(3) * math.cos(t), cy + d / math.sqrt(3) * math.sin(t)
            part |= (xx + 0.5 - px) ** 2 + (yy + 0.5 - py) ** 2 <= radius * radius
        mask |= ndi.binary_fill_holes(part)
    r = separate_objects(mask, "종자", {"split": True})
    labels = r["labels"]
    rgb = np.full(labels.shape + (3,), 15, np.uint8)
    rgb[labels > 0] = (200, 175, 120)
    return rgb, labels, r["objects"]


SCENES = {"1200dpi": (74.0, 1.0), "600dpi": (40.0, 0.54)}


@pytest.fixture(scope="module", params=sorted(SCENES))
def drawn(request):
    radius, scale = SCENES[request.param]
    rgb, labels, objects = clump_scene(radius, scale)
    info = {}
    out = draw_qa(rgb, labels, flags=objects, info=info)
    shapes = qa._object_shapes(labels)
    style = qa_style(labels.shape, 2.0 * math.sqrt(float(np.median([a for *_, a in shapes])) / math.pi))
    return request.param, rgb, labels, objects, info, style, out


def suspects(info):
    return [p for p in info["pills"] if p[2] == "suspect"]


def label_of(text):
    return int("".join(ch for ch in text if ch.isdigit()))


def leader_of(info, text):
    got = [ld for ld in info.get("leaders", []) if ld[0] == text]
    assert len(got) <= 1
    return got[0] if got else None


def leader_mask(shape, leader):
    """지시선이 덮는 픽셀(흰 선 + 양쪽 바깥 검은 선 굵기의 선분)."""
    _, (x0, y0, x1, y1), white, black = leader
    m = np.zeros(shape, np.uint8)
    cv2.line(m, (int(x0), int(y0)), (int(x1), int(y1)), 1, int(white) + 2 * int(black), cv2.LINE_8)
    return m > 0


def piece_parts(labels, k):
    """조각 k 둘레 창에서 (창 조각, 조각, 다른 물체, 분리선, 꼭짓점) 마스크."""
    ys, xs = np.nonzero(labels == k)
    y0, x0 = max(0, ys.min() - 12), max(0, xs.min() - 12)
    win = (slice(y0, ys.max() + 13), slice(x0, xs.max() + 13))
    sub = labels[win]
    own = sub == k
    other = (sub > 0) & ~own
    split = own & (ndi.distance_transform_edt(~other) <= 3)
    near = np.zeros(own.shape, np.int32)
    for j in np.unique(sub[other]):
        near += ndi.distance_transform_edt(sub != j) <= 4
    vertex = own & (near >= 2)
    return win, own, other, split, vertex


def test_장면에_쐐기_조각과_물음표_알약이_있다(drawn):
    name, rgb, labels, objects, info, style, out = drawn
    flagged = [o["label"] for o in objects if SUSPECT_FLAG in o["flags"]]
    assert len(flagged) == 3
    assert sorted(label_of(p[0]) for p in suspects(info)) == sorted(flagged)
    for k in flagged:
        _, own, _, split, vertex = piece_parts(labels, k)
        assert split.sum() > 0 and vertex.sum() > 0


def test_물음표_알약은_번호_글자의_3_4_이상이고_줄인_수를_센다(drawn):
    name, rgb, labels, objects, info, style, out = drawn
    target = max(qa.MIN_FONT_PX, math.ceil(qa.SUSPECT_MIN_FONT_RATIO * style["font_px"]))
    fonts = [p[1][4] for p in suspects(info)]
    assert "suspect_shrunk" in info
    assert info["suspect_shrunk"] == sum(1 for f in fonts if f < target)
    assert fonts and min(fonts) >= target, (name, fonts, target)


def test_어느_조각의_물음표인지_알_수_있다(drawn):
    name, rgb, labels, objects, info, style, out = drawn
    yy, xx = np.nonzero(labels)
    for text, (x, y, w, h, f), _ in suspects(info):
        k = label_of(text)
        ld = leader_of(info, text)
        if ld is None:
            d = (xx + 0.5 - (x + w / 2.0)) ** 2 + (yy + 0.5 - (y + h / 2.0)) ** 2
            assert labels[yy[np.argmin(d)], xx[np.argmin(d)]] == k, (name, text)
            continue
        _, (x0, y0, x1, y1), white, black = ld
        # 지시선은 알약 가장자리에서 나와 제 조각 안 한 점에서 끝납니다.
        assert labels[int(y1), int(x1)] == k, (name, text)
        on_edge = (x - 1 <= x0 <= x + w and y - 1 <= y0 <= y + h
                   and min(abs(x0 - x), abs(x0 - (x + w - 1)), abs(y0 - y), abs(y0 - (y + h - 1))) <= 1.5)
        assert on_edge, (name, text, (x0, y0), (x, y, w, h))
        # 지시선 길이: 알약에서 조각까지의 빈칸이 알약 높이의 PILL_MOVE_MAX 배 이하(옮긴 번호 알약과 같은 상한).
        seg = leader_mask(labels.shape, (text, (x0, y0, x1, y1), 1, 0))
        outside = seg & (labels != k)
        outside[y:y + h, x:x + w] = False
        assert np.count_nonzero(outside) <= qa.PILL_MOVE_MAX * h + 2, (name, text)


def test_분리선_꼭짓점_이웃_낟알을_거의_가리지_않는다(drawn):
    name, rgb, labels, objects, info, style, out = drawn
    for text, (x, y, w, h, f), _ in suspects(info):
        k = label_of(text)
        win, own, other, split, vertex = piece_parts(labels, k)
        rect = np.zeros(labels.shape, bool)
        rect[y:y + h, x:x + w] = True
        rect_w = rect[win]
        # 알약 사각형
        assert np.count_nonzero(rect & (labels > 0) & (labels != k)) == 0, (name, text, "이웃 물체")
        assert np.count_nonzero(rect_w & vertex) == 0, (name, text, "꼭짓점")
        assert np.count_nonzero(rect_w & split) <= 0.05 * split.sum(), (name, text, "분리선")
        # 알약 + 지시선
        marks = rect.copy()
        ld = leader_of(info, text)
        if ld is not None:
            marks |= leader_mask(labels.shape, ld)
        area = int(np.count_nonzero(labels == k))
        assert np.count_nonzero(marks[win] & split) <= 0.10 * split.sum(), (name, text, "분리선(선 포함)")
        assert np.count_nonzero(marks & (labels > 0) & (labels != k)) <= 0.05 * area, (name, text, "이웃(선 포함)")


def test_겹침_없음_못_놓음_없음_사진_안_다른_번호_그대로(drawn):
    name, rgb, labels, objects, info, style, out = drawn
    H, W = labels.shape
    pills = info["pills"]
    rects = [p[1][:4] for p in pills]
    for i in range(len(rects)):
        x, y, w, h = rects[i]
        assert 0 <= x and 0 <= y and x + w <= W and y + h <= H
        for j in range(i + 1, len(rects)):
            assert not qa._rects_overlap(rects[i], rects[j]), (pills[i], pills[j])
    assert info["pills_unplaced"] == []
    # 지시선은 제 알약 말고는 어떤 알약과도 닿지 않고, 지시선끼리도 닿지 않습니다.
    masks = {ld[0]: leader_mask(labels.shape, ld) for ld in info.get("leaders", [])}
    for text, m in masks.items():
        for t2, (x, y, w, h, f), _ in pills:
            if t2 != text:
                assert not m[y:y + h, x:x + w].any(), (name, text, t2)
        for t2, m2 in masks.items():
            if t2 != text:
                assert not (m & m2).any(), (name, text, t2)
    # 다른 물체의 번호 알약은 물체 안 첫 자리(_number_pill_plan 의 'inside') 그대로입니다.
    marks_by_label = qa._flags_by_label(objects)
    for k, contours, anchor, area in qa._object_shapes(labels):
        if SUSPECT_FLAG in marks_by_label.get(k, ()):
            continue
        mark = qa.CAUTION_MARK if any(f in marks_by_label.get(k, ()) for f in qa.CAUTION_FLAGS) else ""
        text = str(k) + mark
        mode, rect = qa._number_pill_plan(labels, k, area, text, (anchor[0] + 0.5, anchor[1] + 0.5),
                                          style["font_px"], qa.PILL_MAX_COVER)
        (got,) = [p for p in pills if p[0] == text]
        assert mode == "inside" and tuple(got[1]) == tuple(int(v) for v in rect), (name, text)


def test_도구_범례의_물음표_줄이_기본_방식_지시선을_설명한다():
    """도구 범례의 '?' 줄은 기본 방식(빈 배경 + 지시선)과 맞고, 번호 알약 줄의 '지시선 없음'은 번호 알약에만 걸립니다."""
    import importlib.util
    import os

    assert qa._SUSPECT_PLACE == "leader"
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    spec = importlib.util.spec_from_file_location("phase3_qa_wedge", os.path.join(root, "tools", "phase3_qa.py"))
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    lines = tool.legend_lines()
    (line,) = [x for x in lines if "번호 옆 '%s'" % qa.SUSPECT_MARK in x]
    assert "가까운 빈 배경" in line and "곧은 흰 선(바깥에 검은 선)" in line and "제 물체 안까지" in line
    line.encode("cp949")
    (number_line,) = [x for x in lines if "번호 알약이 물체 밖 가까이" in x]
    assert "이때 물체와 잇는 선(지시선)은 없습니다" in number_line
    assert "지시선은 위의 '?' 알약에만" in tool.__doc__
