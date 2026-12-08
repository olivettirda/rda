"""'overlay'(왼쪽 위 상자)에서 접은 줄이 작은 영상에서도 보이는지(3차 검증 NEW-3).

예전(f339e01)에는 작은 영상에서 '외 N건' 줄이나 범주 접은 줄(CATEGORY_FOLD)을 말없이 빼서, 주의·범주가 더
있다는 것을 그림에서 알 수 없었습니다(300 × 450 주의 3 + 범주 2, 60 × 200, 112 × 400, 120 × 120). 아주 좁은
영상(200 × 60)은 상자를 그리지 않으면서 그 사실을 알리지 않았습니다.

지금 규칙: 숨긴 주의가 있으면 '외 N건' 줄, 숨긴 범주가 있으면 CATEGORY_FOLD 줄을 언제나 씁니다(그 줄들이
들어갈 만큼만 상자를 높이 비율보다 키움). 그래도 영상 안에 들지 않으면 상자를 그리지 않고
info['notice_drawn'] = False 로 알리며, 범주도 칠하지 않습니다.

판정: 검정 바탕(상자 바탕도 0)에서 상자 안 밝은 글줄 띠 수 = 줄 수, 그리고 줄 내용.
"""

import numpy as np
import pytest

from plantimg import qa
from plantimg.qa import draw_qa

CAUTIONS = ["축척 없음: 길이·면적이 px 단위입니다", "흐린 테두리가 '배' 범주로 잡힐 수 있습니다",
            "분리 조각 3개는 낟알이 아닐 수 있습니다(번호 옆 ?)"]
CATS = [("배유", (220, 190, 60)), ("배", (255, 230, 100)), ("옅은조직", (90, 70, 40))]


def bands(mask):
    rows = np.nonzero(mask.any(axis=1))[0]
    if rows.size == 0:
        return []
    out = [[rows[0], rows[0]]]
    for r in rows[1:]:
        if r == out[-1][1] + 1:
            out[-1][1] = r
        else:
            out.append([r, r])
    return out


def picture(shape, n_cautions, n_cats):
    rgb = np.zeros(shape + (3,), dtype=np.uint8)
    cat = np.zeros(shape, dtype=np.int32)
    h, w = shape
    for j in range(n_cats):
        cat[h - 4 - 2 * j:h - 3 - 2 * j, w // 2:] = j + 1             # 아래쪽 가는 띠(상자와 떨어짐)
    names = ["배경"] + [n for n, _ in CATS[:n_cats]]
    info = {}
    out = draw_qa(rgb, np.zeros(shape, dtype=np.int32), banner=CAUTIONS[:n_cautions] or None,
                  category_labels=cat if n_cats else None, category_names=names if n_cats else None,
                  category_colors=dict(CATS[:n_cats]), notice_area="overlay", info=info)
    return out, cat, info


@pytest.mark.parametrize("shape, n_cautions, n_cats", [
    ((300, 450), 3, 2), ((300, 450), 3, 3), ((60, 200), 3, 2), ((60, 200), 3, 3), ((112, 400), 3, 2),
    ((112, 400), 3, 3), ((120, 120), 3, 2), ((120, 120), 3, 3), ((200, 300), 3, 3), ((60, 200), 1, 3)])
def test_fold_rows_are_always_visible(shape, n_cautions, n_cats):
    out, cat, info = picture(shape, n_cautions, n_cats)
    assert info["notice_drawn"] is True and out.shape == shape + (3,)
    rows = info["notice_rows"]
    kinds = [k for k, _ in rows]
    hidden, hidden_k = info["hidden_cautions"], info["hidden_categories"]
    assert kinds.count("label") + hidden == n_cautions
    if hidden:
        assert ("fold", qa.NOTICE_FOLD % hidden) in rows
    shown = [t for k, t in rows if k == "category"]
    assert len(shown) + hidden_k == n_cats
    if hidden_k:
        assert " ".join(t for k, t in rows if k == "category_fold") == qa.CATEGORY_FOLD % hidden_k
    assert hidden or hidden_k                                           # 작은 영상: 무엇인가 접힘
    # 그린 그림: 상자 안 글줄 수 = 줄 수(접은 줄도 실제로 보임), 상자 밖에는 글자가 없음.
    x0, y0, x1, y1 = info["notice_box"]
    assert 0 <= x0 < x1 <= shape[1] and 0 <= y0 < y1 <= shape[0]
    lit = out[..., :].max(axis=2) > 64
    lit[cat > 0] = False
    inside = np.zeros(shape, dtype=bool)
    inside[y0:y1, x0:x1] = True
    assert not (lit & ~inside).any()
    assert len(bands(lit & inside)) == len(rows)
    # 이름을 쓴 범주만 칠합니다.
    for j, (name, colour) in enumerate(CATS[:n_cats]):
        band = cat == j + 1
        painted = np.all(out[band] == np.asarray(colour, dtype=np.uint8))
        named = any(t == name or (t.endswith("…") and name.startswith(t[:-1])) for t in shown)
        assert painted == named, name


@pytest.mark.parametrize("n_cautions, n_cats", [(3, 2), (3, 3)])
def test_box_that_cannot_fit_is_reported_not_silently_dropped(n_cautions, n_cats):
    """200 × 60(너비 60): 꼭 써야 하는 줄이 여백을 줄여도 들지 않습니다. 상자를 그리지 않고 알립니다."""
    shape = (200, 60)
    out, cat, info = picture(shape, n_cautions, n_cats)
    assert info["notice_drawn"] is False and info["notice_box"] is None and info["notice_rows"] == []
    assert info["hidden_cautions"] == n_cautions and info["hidden_categories"] == n_cats
    assert not out.any()                                                # 상자도, 범주 색도 그리지 않음
    p = qa.notice_plan(shape, CAUTIONS[:n_cautions], [n for n, _ in CATS[:n_cats]], "overlay")
    assert p["drawn"] is False and p["box"] is None
    # 같은 그림을 'below' 로 그리면 모두 씁니다.
    info = {}
    below = draw_qa(np.zeros(shape + (3,), np.uint8), np.zeros(shape, np.int32), banner=CAUTIONS[:n_cautions],
                    category_labels=cat, category_names=["배경"] + [n for n, _ in CATS[:n_cats]],
                    category_colors=dict(CATS[:n_cats]), info=info)
    assert info["notice_drawn"] is True and info["hidden_cautions"] == 0 and info["hidden_categories"] == 0
    assert below.shape[0] > shape[0]


def test_narrow_image_with_one_caution_still_gets_a_box():
    """200 × 60 이라도 주의 한 줄은 여백을 줄인 배치로 씁니다(예전에는 상자 없음)."""
    shape = (200, 60)
    out, cat, info = picture(shape, 1, 0)
    assert info["notice_drawn"] is True and info["notice_box"] is not None
    assert [k for k, _ in info["notice_rows"]][0] == "label"
    x0, y0, x1, y1 = info["notice_box"]
    assert x1 <= shape[1] and (out[y0:y1, x0:x1].max(axis=2) > 64).any()
