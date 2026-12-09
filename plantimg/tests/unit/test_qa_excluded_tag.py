"""plantimg.qa.draw_qa 의 excluded 원소 'tag'(2026-12-09 더함, docs/PHASE4_PLAN.md 8장 'QA/<원본 이름>_QA.jpg').

내보내기는 사용자가 뺀 물체를 라벨에서 지운 사본을 그리고, excluded 에 {'bbox': [...], 'tag': '5 뺌'} 을 넣습니다.
- 'tag' 가 있으면 그 글을 알약에 씁니다(EXCLUDED_TAGS 대신).
- 'tag' 를 이유 글과 같게 주면 'tag' 없는 그림과 같습니다(git 없이 도는 동치 시험).
  고치기 전 판(커밋 71268fb)의 qa.py 와 픽셀까지 견주는 비교는 git 이 필요하고, 뒤 단계에서 그림 규칙을 일부러 바꾸면
  영구히 실패하므로 시험에 두지 않고 2026-12-09 단계 증거(보고서의 실행 출력)로만 남겼습니다(검증 V-TQ-01).
- EXCLUDED_TAGS 는 그대로입니다.
"""

import math

import numpy as np
import pytest

from plantimg.pipeline import separate_objects
from plantimg.qa import EXCLUDED_TAGS, MISSING_GLYPH, draw_qa


def ell(shape, cx, cy, a, b, deg=0.0):
    yy, xx = np.mgrid[0:shape[0], 0:shape[1]]
    x = xx + 0.5 - cx
    y = yy + 0.5 - cy
    t = math.radians(deg)
    u = x * math.cos(t) + y * math.sin(t)
    v = -x * math.sin(t) + y * math.cos(t)
    return (u / a) ** 2 + (v / b) ** 2 <= 1.0


@pytest.fixture(scope="module")
def scene():
    """낟알 6개(하나는 왼쪽 변에 닿음)의 작은 합성 장면과 그 분리 결과."""
    shape = (240, 360)
    mask = np.zeros(shape, dtype=bool)
    centres = [(8, 120), (80, 60), (180, 60), (280, 70), (110, 170), (230, 180)]
    for i, (cx, cy) in enumerate(centres):
        mask |= ell(shape, cx, cy, 34, 18, 20 * i)
    rgb = np.zeros(shape + (3,), dtype=np.uint8)
    rgb[...] = 12
    rgb[mask] = 190
    res = separate_objects(mask, "종자")
    assert res["n_objects"] == 5 and [e["reason"] for e in res["excluded"]] == ["edge"]
    return rgb, res


def user_item(labels, k, tag):
    ys, xs = np.nonzero(labels == k)
    return {"bbox": [int(xs.min()), int(ys.min()), int(xs.max() - xs.min() + 1), int(ys.max() - ys.min() + 1)],
            "tag": tag}


def without(labels, k):
    lab = labels.copy()
    lab[lab == k] = 0
    return lab


def test_EXCLUDED_TAGS_는_그대로다():
    assert EXCLUDED_TAGS == {"edge": "테두리", "small": "작음"}


@pytest.mark.parametrize("area", ["below", "overlay"])
def test_tag_를_이유_글과_같게_주면_tag_없는_그림과_같다(scene, area):
    rgb, res = scene
    ex = res["excluded"] + [{"reason": "small", "bbox": [300, 200, 20, 15]}]
    same = [dict(e, tag=EXCLUDED_TAGS[e["reason"]]) for e in ex]
    i1, i2 = {}, {}
    a = draw_qa(rgb, res["labels"], flags=res["objects"], excluded=ex, banner=["축척 없음"], notice_area=area, info=i1)
    b = draw_qa(rgb, res["labels"], flags=res["objects"], excluded=same, banner=["축척 없음"], notice_area=area, info=i2)
    assert np.array_equal(a, b) and i1 == i2


def test_tag_를_주면_그_글을_알약에_쓴다(scene):
    rgb, res = scene
    lab = without(res["labels"], 3)
    ex = res["excluded"] + [user_item(res["labels"], 3, "3 뺌")]
    info = {}
    out = draw_qa(rgb, lab, flags=res["objects"], excluded=ex, notice_area="below", info=info)
    tags = [(t, r) for t, r, kind in info["pills"] if kind == "tag"]
    assert [t for t, _ in tags] == ["테두리", "3 뺌"]
    assert info["pills_unplaced"] == []
    numbers = [t for t, _, kind in info["pills"] if kind == "number"]
    assert "3" not in numbers and len(numbers) == 4               # 지운 물체의 번호 알약은 없음
    # 알약은 뺀 물체 경계 상자의 왼쪽 위 근처에 있습니다
    x, y, w, h = ex[-1]["bbox"]
    px, py = tags[1][1][:2]
    assert abs(px - x) <= 12 and abs(py - y) <= 12
    # tag 없이 같은 상자를 주면(이유 없음) 알약이 없고 그림이 다릅니다
    plain = draw_qa(rgb, lab, flags=res["objects"], excluded=res["excluded"] + [{"bbox": ex[-1]["bbox"]}],
                    notice_area="below")
    assert out.shape == plain.shape and not np.array_equal(out, plain)


@pytest.mark.parametrize("tag", [None, "", "   "])
def test_tag_가_None_이나_빈_글이면_알약_없이_점선만_그린다(scene, tag):
    rgb, res = scene
    lab = without(res["labels"], 2)
    item = user_item(res["labels"], 2, tag)
    info = {}
    out = draw_qa(rgb, lab, excluded=[item], info=info)
    assert [t for t, _, kind in info["pills"] if kind == "tag"] == []
    no_box = draw_qa(rgb, lab)
    assert not np.array_equal(out, no_box)                         # 점선 상자는 그림
    reasonless = draw_qa(rgb, lab, excluded=[{"bbox": item["bbox"]}])
    assert np.array_equal(out, reasonless)


@pytest.mark.parametrize("tag, words", [
    (5, "문자열"),
    ("5\n뺌", "줄바꿈"),
    ("5\t뺌", "제어 문자"),
])
def test_잘못된_tag_는_ValueError(scene, tag, words):
    rgb, res = scene
    with pytest.raises(ValueError, match=words):
        draw_qa(rgb, res["labels"], excluded=[{"bbox": [10, 10, 20, 20], "tag": tag}])


def test_글꼴에_없는_글자는_물음표로_쓴다(scene):
    rgb, res = scene
    info = {}
    draw_qa(rgb, res["labels"], excluded=[{"bbox": [150, 200, 30, 20], "tag": "5 \U0001F600"}], info=info)
    tags = [t for t, _, kind in info["pills"] if kind == "tag"]
    assert tags == ["5 " + MISSING_GLYPH]
