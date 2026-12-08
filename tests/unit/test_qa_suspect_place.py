"""QA 그림: 분리 의심 '?' 알약이 제 쐐기 조각 위나 바로 곁에 놓이는지(독립 검증 VI-02).

VI-02: '?' 알약을 번호 글자의 3/4 이상으로 키운 뒤(검증 QA-R3-3), 사진이 크면(1200 dpi 낟알 크기) 세 원 덩어리의
쐐기 조각 '?' 알약이 조각에서 떨어져 이웃 낟알 옆에 놓였습니다(1200 dpi 장면 12/12, 14000 × 9900 장면 30/30 이 알약
가운데에서 가장 가까운 물체가 이웃 낟알). 쐐기 조각은 세 낟알에 둘러싸여 배경에 거의 닿지 않으므로, 조각을 25 %
넘게 가리지 않는 3/4 크기 알약의 '물체 밖 빈자리'는 모두 이웃 낟알 위입니다.

약속(plantimg/qa.py, 고친 뒤): 분리 의심 '?' 알약은
- 제 물체 위(가리는 넓이 SUSPECT_MAX_COVER 이하)나 바로 곁(알약에서 제 물체 픽셀까지 픽셀 중심 거리가
  윤곽 띠 너비 + 2 + 알약 사이 여유 이하)에 놓이고,
- 알약 가운데에서 가장 가까운 물체가 제 물체입니다(다른 물체보다 제 물체에 더 가까움).
- 이 둘을 지키는 자리가 3/4 크기에 없으면 글자를 3/4·1/2·11 px 로 줄여 찾습니다(위치를 크기보다 먼저 지킴).
  그래도 없으면 물체 가운데에 11 px 로 둡니다(비어 있을 때).
- 겹침 0 은 그대로입니다.

기대값의 출처: 장면은 tools 없이 여기서 만듭니다. 현미 1200 dpi 크기(반축 120 × 68 px) 낱알 7개와, 반지름 74 px 원
세 개를 중심 사이 2R − 3 으로 붙인 덩어리 3개(검증 스크립트 gen_dense.py 의 g1200 과 같은 크기)를
separate_objects(종자, 분리 켬)로 나눕니다. 가운데 쐐기 조각 3개가 분리 의심입니다(실행해서 확인). 고치기 전
판에서는 세 '?' 알약 모두 가장 가까운 물체가 이웃 낟알이고 조각과의 거리가 15~16 px 였습니다(실행 출력).

VR-03(그 뒤 독립 확인): 위 약속대로 하면 알약이 쐐기 조각의 분리선·꼭짓점과 이웃 낟알을 가렸습니다. 그래서 기본
방식을 '지시선'으로 바꿨습니다(plantimg/qa.py _SUSPECT_PLACE). 3/4 크기 알약을 가까운 빈 배경에 두고 알약 가장자리에서
제 조각 안 한 점까지 짧은 흰 선 + 바깥 검은 선을 긋습니다. 그래서 아래 두 시험은 '지시선이 있는 알약'도 받아들입니다.
- 지시선 알약: 선의 끝이 제 조각 안이고, 선의 시작이 알약 가장자리(1.5 px 안)이면 어느 물체의 '?' 인지 알 수 있습니다.
- 지시선이 없는 알약: 예전 약속(가장 가까운 물체가 제 조각, 제 조각 위나 바로 곁)을 그대로 봅니다.
크기·가림의 새 목표는 test_qa_suspect_wedge.py 가 봅니다.
"""

import math

import cv2
import numpy as np
import pytest
from scipy import ndimage as ndi

from plantimg import qa
from plantimg.pipeline import separate_objects
from plantimg.qa import SUSPECT_FLAG, draw_qa, qa_style


def clump_scene(n_clumps=3, seed=5, H=1100, W=1700):
    rng = np.random.default_rng(seed)
    mask = np.zeros((H, W), bool)
    yy, xx = np.mgrid[0:H, 0:W]
    for (cx, cy, ang) in [(200, 200, 10), (520, 180, 80), (850, 210, 35), (1200, 190, 150), (1500, 230, 60),
                          (230, 900, 120), (1450, 900, 20)]:
        m = np.zeros((H, W), np.uint8)
        cv2.ellipse(m, (cx, cy), (120, 68), ang, 0, 360, 1, -1)
        mask |= m > 0
    for i in range(n_clumps):
        cx, cy = 450 + i * 400, 620 + (i % 2) * 60
        radius = 74.0
        d = 2 * radius - 3
        base = rng.uniform(0, 360)
        part = np.zeros((H, W), bool)
        for q in range(3):
            t = math.radians(base + 120 * q)
            px, py = cx + d / math.sqrt(3) * math.cos(t), cy + d / math.sqrt(3) * math.sin(t)
            part |= (xx + 0.5 - px) ** 2 + (yy + 0.5 - py) ** 2 <= radius * radius
        mask |= ndi.binary_fill_holes(part)
    return separate_objects(mask, "종자", {"split": True})


@pytest.fixture(scope="module")
def drawn():
    r = clump_scene()
    labels = r["labels"]
    rgb = np.full(labels.shape + (3,), 15, np.uint8)
    rgb[labels > 0] = (200, 175, 120)
    info = {}
    draw_qa(rgb, labels, flags=r["objects"], info=info)
    shapes = qa._object_shapes(labels)
    style = qa_style(labels.shape, 2.0 * math.sqrt(float(np.median([a for *_, a in shapes])) / math.pi))
    return r, labels, info, style


def leader_of(info, text):
    """그 알약의 지시선((x0, y0), (x1, y1)) 또는 None. (x0, y0) 은 알약 쪽 시작, (x1, y1) 은 물체 안 끝입니다."""
    for t, (x0, y0, x1, y1), _white, _black in info.get("leaders", []):
        if t == text:
            return (x0, y0), (x1, y1)
    return None


def leader_points_to_own(labels, leader, k, rect):
    """지시선 끝이 제 조각 안이고, 시작이 알약 사각형 가장자리(1.5 px 안)인가."""
    (x0, y0), (x1, y1) = leader
    x, y, w, h = rect
    end_ok = 0 <= y1 < labels.shape[0] and 0 <= x1 < labels.shape[1] and int(labels[y1, x1]) == k
    dx = max(x - x0, 0, x0 - (x + w - 1))
    dy = max(y - y0, 0, y0 - (y + h - 1))
    on_edge = math.hypot(dx, dy) <= 1.5 and not (x + 1 < x0 < x + w - 2 and y + 1 < y0 < y + h - 2)
    return end_ok and on_edge


def nearest_label(labels, cx, cy):
    yy, xx = np.nonzero(labels)
    d = (xx + 0.5 - cx) ** 2 + (yy + 0.5 - cy) ** 2
    i = int(np.argmin(d))
    return int(labels[yy[i], xx[i]])


def test_장면에_쐐기_조각_분리_의심이_셋(drawn):
    r, labels, info, style = drawn
    flagged = [o["label"] for o in r["objects"] if SUSPECT_FLAG in o["flags"]]
    assert len(flagged) == 3
    assert style["font_px"] >= 40                    # 1200 dpi 낟알 크기의 번호 글자
    sus = [p for p in info["pills"] if p[2] == "suspect"]
    assert sorted(int(t[:-1]) for t, _, _ in sus) == sorted(flagged)
    assert info["pills_unplaced"] == []


def test_물음표_알약_가운데에서_가장_가까운_물체는_제_쐐기_조각(drawn):
    r, labels, info, style = drawn
    for text, (x, y, w, h, f), kind in info["pills"]:
        if kind != "suspect":
            continue
        k = int(text[:-1])
        leader = leader_of(info, text)
        if leader is not None:                    # VR-03: 지시선이 제 조각을 가리킴
            assert leader_points_to_own(labels, leader, k, (x, y, w, h)), (text, leader, (x, y, w, h))
            continue
        assert nearest_label(labels, x + w / 2.0, y + h / 2.0) == k, (text, (x, y, w, h, f))


def test_물음표_알약은_제_조각_위나_바로_곁이고_조각을_25_퍼센트_넘게_가리지_않는다(drawn):
    r, labels, info, style = drawn
    reach = style["outline_white"] // 2 + style["outline_black"]
    for text, (x, y, w, h, f), kind in info["pills"]:
        if kind != "suspect":
            continue
        k = int(text[:-1])
        own = labels == k
        rect = np.zeros(labels.shape, bool)
        rect[y:y + h, x:x + w] = True
        leader = leader_of(info, text)
        if leader is not None:                    # VR-03: 지시선 알약은 떨어져 있어도 선이 제 조각까지 이어짐
            assert leader_points_to_own(labels, leader, k, (x, y, w, h)), (text, leader)
        else:
            near = float(ndi.distance_transform_edt(~rect)[own].min())   # 알약 ~ 제 조각 픽셀 중심 거리
            gap = max(1, int(f) // 8)
            assert near <= reach + 2 + gap, (text, near)
        assert np.count_nonzero(own & rect) <= qa.SUSPECT_MAX_COVER * np.count_nonzero(own), text
        assert f >= qa.MIN_FONT_PX


def test_알약끼리_겹치지_않는다(drawn):
    r, labels, info, style = drawn
    rects = [p[1][:4] for p in info["pills"] if p[1] is not None]
    for i in range(len(rects)):
        for j in range(i + 1, len(rects)):
            assert not qa._rects_overlap(rects[i], rects[j])
