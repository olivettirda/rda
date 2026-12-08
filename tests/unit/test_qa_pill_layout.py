"""빽빽한 장면에서 알약(번호·'!'·'?'·'테두리'·'작음')끼리, 그리고 'overlay' 안내 상자와 겹치지 않는지
(3차 검증 NEW-1, V-04/QA-1 잔여).

예전(f339e01)에는 안내 상자 밑에서 밀려난 알약이 다른 알약 위에 겹쳐 그려졌습니다(빽빽한 합성 장면에서 글자
잉크가 겹친 쌍 28·42·81 개). 지금 규칙(plantimg/qa.py 모듈 설명 '알약 자리'):

- 어떤 두 알약도 겹치지 않습니다. 'overlay' 에서는 어떤 알약도 안내 상자에 걸리지 않습니다.
- 옮긴 알약은 자기 물체 가까이 있습니다: 알약과 물체 경계 상자 사이 빈칸 ≤ PILL_MOVE_MAX × 알약 높이
  (아주 작은 물체는 윤곽 띠 너비를 더함. 상자에 가린 물체는 상자 바깥까지의 거리 + PILL_UNDER_MOVE_MAX × 알약 높이).
- 'below' 에서는 상자가 없으므로 안내 때문에 알약을 옮기지 않습니다(안내가 없을 때와 같은 자리).

판정은 draw_qa(info=dict) 가 알려 준 알약 사각형과, 그린 그림의 픽셀(알약 글자 픽셀이 모두 흰색 255 로 남아
있는가: 다른 알약이 위에 겹치면 60 % 검정 바탕에 덮여 어두워짐)로 합니다.
"""

import math

import cv2
import numpy as np
import pytest
from scipy import ndimage

from plantimg import qa
from plantimg.qa import draw_qa

B1 = ["축척 없음: 길이·면적이 px 단위입니다"]
B3 = B1 + ["흐린 테두리가 '배' 범주로 잡힐 수 있습니다", "분리 조각 3개는 낟알이 아닐 수 있습니다(번호 옆 ?)"]


def scene(H, W, a, b, sp, seed=1):
    """검정 바탕에 낟알 모양 타원을 sp 간격 격자로 빽빽하게 놓은 장면. 7 번째마다 분리(!) 표시."""
    rng = np.random.default_rng(seed)
    lab = np.zeros((H, W), np.int32)
    k = 0
    for y in np.arange(sp * 0.6, H - sp * 0.5, sp):
        for x in np.arange(sp * 0.6, W - sp * 0.5, sp):
            k += 1
            centre = (int(x + rng.uniform(-sp * .1, sp * .1)), int(y + rng.uniform(-sp * .1, sp * .1)))
            cv2.ellipse(lab, centre, (a, b), float(rng.uniform(0, 180)), 0, 360, k, -1)
    rgb = np.full((H, W, 3), 15, np.uint8)
    rgb[lab > 0] = (200, 175, 120)
    flags = {i: ["split"] for i in range(1, k + 1, 7)}
    return rgb, lab, flags, k


def excluded_items(shape, sp):
    """뺀 물체 몇 개(가장자리·작음): 이유 알약도 다른 알약과 겹치면 안 됩니다."""
    H, W = shape
    return [{"reason": "edge", "bbox": [0, int(sp * 0.2), int(sp * 0.3), int(sp * 0.3)]},
            {"reason": "small", "bbox": [int(W * 0.5), int(sp * 0.05), 4, 4]},
            {"reason": "small", "bbox": [int(sp * 0.05), int(H * 0.5), 4, 4]}]


SCENES = {
    "1600x1100_330": (1100, 1600, 30, 17, 70),
    "2480x3508_368": (3508, 2480, 60, 34, 150),
}


@pytest.fixture(scope="module", params=sorted(SCENES))
def dense(request):
    H, W, a, b, sp = SCENES[request.param]
    rgb, lab, flags, k = scene(H, W, a, b, sp)
    return rgb, lab, flags, k, excluded_items((H, W), sp)


def overlapping_pairs(rects):
    """사각형 (x, y, w, h) 목록에서 겹치는 쌍의 수(맞닿기만 한 것은 겹침이 아님)."""
    r = np.asarray(rects, dtype=np.int64).reshape(-1, 4)
    x0, y0, x1, y1 = r[:, 0], r[:, 1], r[:, 0] + r[:, 2], r[:, 1] + r[:, 3]
    over = ((x0[:, None] < x1[None, :]) & (x0[None, :] < x1[:, None])
            & (y0[:, None] < y1[None, :]) & (y0[None, :] < y1[:, None]))
    return int(np.triu(over, 1).sum())


def glyph_hidden(out, pills):
    """알약 글자 픽셀(덮임 255) 중 흰색 255 가 아닌 픽셀이 있는 알약의 글 목록(다른 알약·상자에 덮인 것)."""
    bad = []
    for text, (x, y, w, h, f), _ in pills:
        mask, _, _ = qa._text_ink(text, f, 600)
        gh, gw = mask.shape
        gx, gy = x + (w - gw) // 2, y + (h - gh) // 2
        if not np.all(out[gy:gy + gh, gx:gx + gw][mask == 255] == 255):
            bad.append(text)
    return bad


def gap(rect, bbox):
    """알약 사각형 (x, y, w, h) 과 물체 경계 상자 (x0, y0, x1, y1)(끝 포함) 사이 빈 픽셀 수(유클리드)."""
    x, y, w, h = rect[:4]
    dx = max(0, bbox[0] - (x + w), x - (bbox[2] + 1))
    dy = max(0, bbox[1] - (y + h), y - (bbox[3] + 1))
    return math.hypot(dx, dy)


@pytest.mark.parametrize("notice_area", ["overlay", "below"])
@pytest.mark.parametrize("banner", [B1, B3], ids=["1줄", "3줄"])
def test_dense_scene_pills_never_overlap(dense, notice_area, banner):
    rgb, lab, flags, k, excluded = dense
    info = {}
    out = draw_qa(rgb, lab, flags=flags, excluded=excluded, banner=banner, notice_area=notice_area, info=info)
    pills = info["pills"]
    numbered = [p for p in pills if p[2] != "tag"]
    assert info["pills_unplaced"] == [] and len(numbered) == k          # 물체마다 번호 알약 하나
    assert sorted(int(t.rstrip("!?")) for t, _, _ in numbered) == list(range(1, k + 1))
    assert sum(1 for p in pills if p[2] == "tag") == len(excluded)
    assert overlapping_pairs([r[:4] for _, r, _ in pills]) == 0        # 알약 사각형이 겹치는 쌍 0
    assert glyph_hidden(out[:lab.shape[0]], pills) == []               # 글자는 모두 보임(잉크 겹침 0)
    for _, (x, y, w, h, f), _ in pills:
        assert 0 <= x and x + w <= lab.shape[1] and 0 <= y and y + h <= lab.shape[0]
        assert f >= qa.MIN_FONT_PX
    if notice_area == "overlay":
        x0, y0, x1, y1 = info["notice_box"]
        assert (lab[y0:y1, x0:x1] > 0).any()                           # 상자가 물체를 덮는 장면
        assert info["pills_moved"] > 0
        box = (x0, y0, x1 - x0, y1 - y0)
        assert not [t for t, r, _ in pills if qa._rects_overlap(r[:4], box)]   # 상자 글자와 겹치는 알약 0
    else:
        assert info["notice_box"] is None and out.shape[0] > lab.shape[0]


@pytest.mark.parametrize("notice_area", ["overlay", "below"])
def test_moved_pills_stay_next_to_their_object(dense, notice_area):
    rgb, lab, flags, k, excluded = dense
    info = {}
    draw_qa(rgb, lab, flags=flags, banner=B3, notice_area=notice_area, info=info)
    assert info["pills_far"] == 0
    style = qa.qa_style(lab.shape, None)
    reach = 3 * max(1, style["halo"]) + 1                               # 윤곽 띠 너비보다 넉넉히
    boxes = ndimage.find_objects(lab)
    guard = None
    if notice_area == "overlay":
        x0, y0, x1, y1 = info["notice_box"]
        g = qa._box_gap(qa._notice_layout(lab.shape, B3))
        guard = (x0, y0, x1 + g, y1 + g)
    for text, rect, _ in info["pills"]:
        j = int(text.rstrip("!?"))
        sl = boxes[j - 1]
        bbox = (sl[1].start, sl[0].start, sl[1].stop - 1, sl[0].stop - 1)
        h = rect[3]
        limit = qa.PILL_MOVE_MAX * h + reach
        if guard is not None and bbox[0] < guard[2] and bbox[1] < guard[3]:
            # 상자에 걸린 물체: 상자(와 여유) 바깥까지의 거리 + PILL_UNDER_MOVE_MAX × 알약 높이
            out_reach = min(guard[3] - bbox[1], guard[2] - bbox[0])
            limit = max(limit, out_reach + qa.PILL_UNDER_MOVE_MAX * h + reach)
        assert gap(rect, bbox) <= limit, (text, rect, bbox)


def test_below_does_not_move_pills_for_notices(dense):
    """'below' 의 알약 자리는 안내가 없을 때와 같습니다(상자가 사진을 가리지 않음). 'overlay' 는 상자 밑 알약을 옮깁니다."""
    rgb, lab, flags, k, excluded = dense
    plain, below, over = {}, {}, {}
    ref = draw_qa(rgb, lab, flags=flags, excluded=excluded, info=plain)
    out = draw_qa(rgb, lab, flags=flags, excluded=excluded, banner=B3, notice_area="below", info=below)
    draw_qa(rgb, lab, flags=flags, excluded=excluded, banner=B3, notice_area="overlay", info=over)
    assert below["pills"] == plain["pills"]
    assert np.array_equal(out[:lab.shape[0]], ref)                       # 사진 부분은 픽셀까지 같음
    assert over["pills"] != plain["pills"]


def test_pills_blocked_by_each_other_are_moved_not_stacked():
    """물체 두 개가 거의 같은 자리에 번호를 쓰려는 경우(가는 두 물체가 맞닿음): 두 번째 알약을 옮깁니다."""
    shape = (200, 300)
    rgb = np.full(shape + (3,), 20, np.uint8)
    lab = np.zeros(shape, np.int32)
    lab[80:120, 100:150] = 1
    lab[80:120, 150:200] = 2                                             # 1·2 가 맞닿은 두 네모
    lab[121:126, 100:200] = 3                                            # 아래에 붙은 가는 띠
    rgb[lab > 0] = 200
    info = {}
    out = draw_qa(rgb, lab, flags={3: ["split"]}, info=info)
    pills = info["pills"]
    assert len(pills) == 3 and overlapping_pairs([r[:4] for _, r, _ in pills]) == 0
    assert glyph_hidden(out, pills) == []
