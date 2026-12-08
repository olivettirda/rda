"""QA 그림: 분리 의심 '?' 알약의 글자 크기(검증 QA-R3-3, 사용자 결정 '추천안대로').

QA-R3-3: 분리 의심 '?' 알약이 11~13 px 로, 같은 그림의 번호 알약(41~56 px)보다 훨씬 작았습니다. 쐐기 조각이 작아
SUSPECT_MAX_COVER(조각의 25 % 이하만 가림) 때문에 글자를 11 px 까지 줄였기 때문입니다.
결정: '?' 알약의 글자를 그 물체 번호 알약 글자 크기의 3/4 이상으로 합니다(번호 알약이 없으면 qa_style 의 font_px 의
3/4). 자리가 없을 때만 지금 규칙대로 줄입니다. 겹침 0·거리 상한 규칙은 그대로입니다.

이 시험에서 '그 물체 번호 알약 글자 크기'는 그 그림의 번호 알약이 받는 글자 크기 qa_style(...)['font_px'] 입니다
(분리 의심 물체의 알약은 '번호 + ?' 한 알약이라, 비교 대상은 같은 그림의 보통 번호 알약입니다). 목표 크기는
max(11, ceil(SUSPECT_MIN_FONT_RATIO × font_px)), SUSPECT_MIN_FONT_RATIO = 0.75 입니다(사진보다 큰 알약은 사진에 들게
줄임). 쐐기 조각 안에 그 크기로 두면 조각을 25 % 넘게 가리므로 알약은 조각 바깥 옆(거리 상한 안)에 놓입니다.
고치기 전 판(71f02ef)에서는 상수가 없고 쐐기 조각의 '?' 알약이 11 px 라 실패합니다.
"""

import math

import cv2
import numpy as np
import pytest
from scipy import ndimage as ndi

from plantimg import qa
from plantimg.pipeline import separate_objects
from plantimg.qa import SUSPECT_FLAG, SUSPECT_MARK, draw_qa, qa_style


def target_font(style):
    return max(qa.MIN_FONT_PX, math.ceil(0.75 * style["font_px"]))


def used_style(labels):
    shapes = qa._object_shapes(labels)
    return qa_style(labels.shape, 2.0 * math.sqrt(float(np.median([a for *_, a in shapes])) / math.pi))


def wedge_scene():
    """세 원 사이의 쐐기 조각(test_qa_suspect.py 와 같은 장면). 4번이 분리 의심."""
    shape = (300, 400)
    rgb = np.full(shape + (3,), 10, dtype=np.uint8)
    yy, xx = np.mgrid[0:shape[0], 0:shape[1]]
    labels = np.zeros(shape, dtype=np.int32)
    for k, (cx, cy) in enumerate([(160, 120), (240, 120), (200, 190)], start=1):
        labels[(xx + 0.5 - cx) ** 2 + (yy + 0.5 - cy) ** 2 <= 38 ** 2] = k
    tri = np.zeros(shape, dtype=np.uint8)
    cv2.fillPoly(tri, [np.array([[185, 138], [215, 138], [200, 160]], dtype=np.int32)], 1)
    labels[(tri > 0) & (labels == 0)] = 4
    rgb[labels > 0] = (196, 160, 104)
    flags = {1: ["split"], 2: ["split"], 3: ["split"], 4: ["split", SUSPECT_FLAG]}
    return rgb, labels, flags


def check_rules(labels, info, style, who=None):
    """알약 겹침 0, 거리 상한(옮긴 알약과 물체 경계 상자 사이 ≤ 윤곽 띠 + 1 + PILL_MOVE_MAX × 알약 높이).

    who: 번호가 없는 알약 글 → 물체 번호(번호 없이 그린 그림). 여기 없는 번호 없는 알약은 겹침만 봅니다."""
    pills = info["pills"]
    rects = [p[1][:4] for p in pills]
    for i in range(len(rects)):
        for j in range(i + 1, len(rects)):
            assert not qa._rects_overlap(rects[i], rects[j]), (pills[i], pills[j])
    reach = style["outline_white"] // 2 + style["outline_black"]
    slices = ndi.find_objects(labels)
    for text, (x, y, w, h, f), kind in pills:
        if kind == "tag":
            continue
        digits = "".join(ch for ch in text if ch.isdigit())
        if not digits and text not in (who or {}):
            continue                     # 번호 없는 '!' 알약(어느 물체인지 글로는 알 수 없음): 겹침만 봅니다
        k = int(digits) if digits else who[text]
        sy, sx = slices[k - 1]
        bbox = (sx.start, sy.start, sx.stop - 1, sy.stop - 1)
        assert float(qa._rect_gap(x, y, w, h, bbox)) <= reach + 1 + qa.PILL_MOVE_MAX * h + 1e-6, text


def test_상수():
    assert qa.SUSPECT_MIN_FONT_RATIO == 0.75 and "SUSPECT_MIN_FONT_RATIO" in qa.__all__


def test_쐐기_조각의_물음표_알약은_번호_글자의_3_4_이상이고_조각_옆에_놓인다():
    rgb, labels, flags = wedge_scene()
    style = used_style(labels)
    info = {}
    out = draw_qa(rgb, labels, flags=flags, info=info)
    (sus,) = [p for p in info["pills"] if p[2] == "suspect"]
    text, (x, y, w, h, f), _ = sus
    assert text == "4" + SUSPECT_MARK
    assert f >= target_font(style) > qa.MIN_FONT_PX
    numbers = [p[1][4] for p in info["pills"] if p[2] == "number"]
    assert numbers == [style["font_px"]] * 3 and f >= 0.75 * min(numbers)
    # 쐐기 조각은 알약에 25 % 넘게 가리지 않습니다(조각 바깥 옆이라 0 px).
    assert int(np.count_nonzero(labels[y:y + h, x:x + w] == 4)) <= qa.SUSPECT_MAX_COVER * np.count_nonzero(labels == 4)
    check_rules(labels, info, style)
    assert info["pills_unplaced"] == []
    # '4?' 글자는 다 보입니다.
    mask, _, _ = qa._text_ink(text, f, 600)
    gh, gw = mask.shape
    gx, gy = x + (w - gw) // 2, y + (h - gh) // 2
    assert np.all(out[gy:gy + gh, gx:gx + gw][mask == 255] == 255)


def test_번호_없이_그려도_물음표_알약은_font_px_의_3_4_이상():
    # 목표 크기는 번호 없이 그려도 font_px 의 3/4 입니다. 검증 VI-02 뒤에는 '?' 알약의 자리(제 물체 위나 바로 곁,
    # 가운데에서 가장 가까운 물체가 제 물체)를 크기보다 먼저 지킵니다. 그래서 목표 크기를 보는 장면은 그 자리가
    # 목표 크기에 있는 낟알 격자입니다(예전에는 아래 쐐기 장면으로 봤습니다).
    rgb, labels, flags = grain_grid()
    style = used_style(labels)
    info = {}
    draw_qa(rgb, labels, flags=flags, numbers=False, info=info)
    sus = [p for p in info["pills"] if p[2] == "suspect"]
    assert len(sus) == len(flags) and all(p[0] == SUSPECT_MARK and p[1][4] >= target_font(style) for p in sus)
    # 쐐기 장면(세 원이 4 px 틈으로 둘러싼 넓이 244 px 조각): 목표 크기(12 px)로는 가운데가 이웃 원보다 조각에 가까운
    # 자리가 없어 11 px 로 줄여 조각 위에 둡니다(조각을 25 % 이하로 가림. 고친 뒤 실행 값).
    rgb, labels, flags = wedge_scene()
    style = used_style(labels)
    info = {}
    draw_qa(rgb, labels, flags=flags, numbers=False, info=info)
    (sus,) = [p for p in info["pills"] if p[2] == "suspect"]
    text, (x, y, w, h, f), _ = sus
    assert text == SUSPECT_MARK and qa.MIN_FONT_PX <= f
    if f < target_font(style):
        assert info["pills_shrunk"] >= 1
        yy, xx = np.nonzero(labels)
        d = (xx + 0.5 - (x + w / 2.0)) ** 2 + (yy + 0.5 - (y + h / 2.0)) ** 2
        assert labels[yy[np.argmin(d)], xx[np.argmin(d)]] == 4               # 가운데에서 가장 가까운 물체가 조각
    assert np.count_nonzero(labels[y:y + h, x:x + w] == 4) <= qa.SUSPECT_MAX_COVER * np.count_nonzero(labels == 4)
    check_rules(labels, info, style, who={SUSPECT_MARK: 4})


def test_큰_분리_의심_물체는_예전처럼_물체_안에_번호_글자_그대로():
    """원(반지름 80) 두 개 가운데 하나가 분리 의심: 알약은 예전처럼 물체 안 가운데에 font_px 그대로입니다."""
    shape = (400, 600)
    rgb = np.full(shape + (3,), 128, dtype=np.uint8)
    yy, xx = np.mgrid[0:shape[0], 0:shape[1]]
    labels = np.zeros(shape, dtype=np.int32)
    for k, (cx, cy) in {1: (150.0, 200.0), 2: (430.0, 200.0)}.items():
        labels[(xx + 0.5 - cx) ** 2 + (yy + 0.5 - cy) ** 2 <= 80 ** 2] = k
    style = used_style(labels)
    info = {}
    draw_qa(rgb, labels, flags={2: ["split", SUSPECT_FLAG]}, info=info)
    (sus,) = [p for p in info["pills"] if p[2] == "suspect"]
    x, y, w, h, f = sus[1]
    assert f == style["font_px"]
    assert x <= 430 <= x + w and y <= 200 <= y + h


def test_자리가_없을_때만_예전_규칙대로_줄인다(monkeypatch):
    """목표 크기의 알약 자리를 찾지 못하면(여기서는 _find_spot 이 목표 크기에 None) 예전처럼 3/4 로 줄여 다시 찾습니다."""
    rgb, labels, flags = wedge_scene()
    style = used_style(labels)
    t = target_font(style)
    h_t = qa._pill_size("4" + SUSPECT_MARK, t)[1]
    real = qa._find_spot

    def no_room_at_target(lab, k, area_limit, bbox, size, *args, **kwargs):
        if k == 4 and size[1] >= h_t:
            return None
        return real(lab, k, area_limit, bbox, size, *args, **kwargs)

    monkeypatch.setattr(qa, "_find_spot", no_room_at_target)
    info = {}
    draw_qa(rgb, labels, flags=flags, info=info)
    (sus,) = [p for p in info["pills"] if p[2] == "suspect"]
    assert sus[1][4] == max(qa.MIN_FONT_PX, qa._round(t * 0.75)) < t
    assert info["pills_shrunk"] >= 1
    check_rules(labels, info, style)


def test_사진보다_큰_목표_알약은_사진에_들게_줄인다():
    """좁은 사진(높이 30 px)에서는 목표 크기 알약이 사진에 들지 않아 사진 높이 - 2 안으로 줄입니다(11 px 이상)."""
    shape = (30, 1200)
    rgb = np.full(shape + (3,), 10, dtype=np.uint8)
    labels = np.zeros(shape, dtype=np.int32)
    labels[5:25, 100:400] = 1
    labels[5:25, 500:800] = 2
    labels[12:18, 900:906] = 3
    info = {}
    draw_qa(rgb, labels, flags={3: ["split", SUSPECT_FLAG]}, info=info)
    sus = [p for p in info["pills"] if p[2] == "suspect"]
    for text, (x, y, w, h, f), _ in sus:
        assert h <= shape[0] - 2 and f >= qa.MIN_FONT_PX
        assert 0 <= y and y + h <= shape[0]
    assert len(sus) + len([t for t in info["pills_unplaced"] if t.endswith(SUSPECT_MARK)]) == 1


def grain_grid(H=900, W=1200, a=60, b=34, sp=140, every=5):
    """낟알(타원) 격자. 2번부터 every 개마다 분리 의심(사방이 다른 낟알에 둘러싸인 낟알)."""
    rng = np.random.default_rng(3)
    labels = np.zeros((H, W), np.int32)
    k = 0
    for y in np.arange(sp * 0.6, H - sp * 0.5, sp):
        for x in np.arange(sp * 0.6, W - sp * 0.5, sp):
            k += 1
            cv2.ellipse(labels, (int(x), int(y)), (a, b), float(rng.uniform(0, 180)), 0, 360, k, -1)
    flags = {i: ["split", SUSPECT_FLAG] for i in range(2, k + 1, every)}
    rgb = np.full((H, W, 3), 15, np.uint8)
    rgb[labels > 0] = (200, 175, 120)
    return rgb, labels, flags


def test_알약보다_큰_분리_의심_낟알은_알약을_제_낟알_위로_옮긴다():
    """낟알 가운데에 목표 크기로 두면 낟알을 25 % 넘게 가리는 경우: 알약을 그 낟알을 25 % 이하로 가리는 가까운 자리로
    옮깁니다(낟알에 걸침). 낟알 밖 옆에 두면 빽빽한 장면에서 이웃 낟알 쪽에 놓여 어느 낟알의 표시인지 헷갈렸습니다."""
    rgb, labels, flags = grain_grid()
    style = used_style(labels)
    info = {}
    draw_qa(rgb, labels, flags=flags, info=info)
    sus = [p for p in info["pills"] if p[2] == "suspect"]
    # 10 개 가운데 8 개는 옮겼고(가운데에 26 px 로 두면 25 % 를 넘음), 2 개는 가운데에 26 px 로 듭니다(고친 뒤 실행 값).
    assert len(sus) == len(flags) == 10 and info["pills_moved"] == 8 and info["pills_beside"] == 0
    for text, (x, y, w, h, f), _ in sus:
        k = int(text[:-1])
        own = labels == k
        hidden = int(np.count_nonzero(own[y:y + h, x:x + w]))
        assert f >= target_font(style), (text, f)
        assert 0 < hidden <= qa.SUSPECT_MAX_COVER * np.count_nonzero(own), text
        yy, xx = np.nonzero(labels)
        d = (yy + 0.5 - (y + h / 2.0)) ** 2 + (xx + 0.5 - (x + w / 2.0)) ** 2
        assert labels[yy[np.argmin(d)], xx[np.argmin(d)]] == k, text      # 알약 가운데에서 가장 가까운 물체가 제 낟알
    check_rules(labels, info, style)
    assert info["pills_unplaced"] == []


@pytest.mark.parametrize("radius, overlap, n", [(40, 3, 3), (30, 3, 3), (60, 4, 3), (40, 3, 4), (30, 2, 4)])
def test_실제_분리_결과의_가운데_조각_물음표_알약(radius, overlap, n):
    """separate_objects 로 나눈 세 원·네 원 덩어리(틈을 메움)의 가운데 조각. 덩어리 둘과 따로 떨어진 원 셋을 한 사진에."""
    d = 2 * radius - overlap
    size = 6 * radius
    if n == 3:
        offs = [(2 * radius, 2 * radius), (2 * radius + d, 2 * radius),
                (2 * radius + d / 2, 2 * radius + d * math.sqrt(3) / 2)]
    else:
        offs = [(radius + 10 + i * d, radius + 10 + j * d) for i in (0, 1) for j in (0, 1)]
    H, W = size, 3 * size
    yy, xx = np.mgrid[0:H, 0:W]
    mask = np.zeros((H, W), dtype=bool)
    for bx in (0, size):
        part = np.zeros((H, W), dtype=bool)
        for cx, cy in offs:
            part |= (xx + 0.5 - (bx + cx)) ** 2 + (yy + 0.5 - cy) ** 2 <= radius ** 2
        mask |= ndi.binary_fill_holes(part)
    for j in range(3):
        mask |= (xx + 0.5 - (2 * size + size / 2)) ** 2 + (yy + 0.5 - (size / 4 + j * size / 3)) ** 2 <= (radius * 0.6) ** 2
    r = separate_objects(mask, "종자", {"split": True})
    labels = r["labels"]
    flagged = [o["label"] for o in r["objects"] if SUSPECT_FLAG in o["flags"]]
    assert len(flagged) >= 2
    rgb = np.full((H, W, 3), 10, dtype=np.uint8)
    rgb[labels > 0] = (196, 160, 104)
    style = used_style(labels)
    info = {}
    draw_qa(rgb, labels, flags=r["objects"], info=info)
    sus = [p for p in info["pills"] if p[2] == "suspect"]
    assert len(sus) == len(flagged)
    for text, rect, _ in sus:
        assert rect[4] >= target_font(style), (text, rect, style["font_px"])
    check_rules(labels, info, style)
    assert info["pills_unplaced"] == []


def test_도구_범례의_물음표_줄에_자리_설명이_한_문장으로_있다():
    import importlib.util
    import os

    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    spec = importlib.util.spec_from_file_location("phase3_qa_suspect_size", os.path.join(root, "tools", "phase3_qa.py"))
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    (line,) = [x for x in tool.legend_lines() if "번호 옆 '%s'" % SUSPECT_MARK in x]
    said = [t for t in line.split(". ") if "가장자리나 바로 곁" in t]
    assert len(said) == 1 and "번호 알약" not in line
    line.encode("cp949")
