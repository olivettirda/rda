"""draw_qa 의 안내 자리 'below'(기본): 사진 아래 흰 여백에 주의 줄과 범주 이름을 씁니다(3차 검증 V-04/QA-1,
NEW-3, OPINION-A 에 대한 주 세션 결정 1).

- 기본값이 'below' 입니다. 쓸 줄이 있으면 (H + 여백, W, 3) 을 돌려주고, 위쪽 H 행은 안내가 없을 때의 그림과 같은
  픽셀입니다(사진 좌표 그대로. 상자가 물체·알약을 가리지 않음). 쓸 줄이 없으면 (H, W, 3) 입니다.
- 여백은 화면 토큰만 씁니다: 바탕 --bg(흰색), 맨 위 나눔선 --separator, '주의'(600) + 이유(400)와 범주 이름은
  --text, 접은 줄은 --text-secondary, 표본색 네모는 --text 테두리.
- 글자는 11 px 이상이고, 영상에 비례해 커져서 make_preview(긴 변 1200)로 줄여도 13 px 이상입니다.
- 긴 줄은 단어 사이(한 단어가 너무 길면 글자 사이)에서 다음 줄로 넘깁니다(잘라 버리지 않음).
- 주의는 NOTICE_BELOW_MAX_CAUTIONS 개까지 모두 씁니다. 영상이 작다고 접지 않고, 분리 의심 줄('번호 옆 ?')은 접지
  않습니다(OPINION-A). 칠한 범주마다 이름 줄이 하나씩 있습니다.
"""

import math

import numpy as np
import pytest
from scipy import ndimage

from plantimg import colors, qa
from plantimg.qa import draw_qa, make_preview, notice_height, notice_plan

NO_SCALE = "축척 없음: 길이·면적이 px 단위입니다"
SUSPECT = "분리 조각 3개는 낟알이 아닐 수 있습니다(번호 옆 ?)"
MIDTONE = "흐린 테두리가 '배' 범주로 잡힐 수 있습니다"
BG = np.asarray(colors.hex_to_rgb(colors.BG), dtype=np.uint8)
RULE = np.asarray(colors.hex_to_rgb(colors.SEPARATOR), dtype=np.uint8)


def disk(shape, cx, cy, r):
    yy, xx = np.mgrid[0:shape[0], 0:shape[1]]
    return (xx + 0.5 - cx) ** 2 + (yy + 0.5 - cy) ** 2 <= r * r


def grains(shape=(300, 400), value=128):
    """회색 사진에 물체 셋. 1번은 왼쪽 위(예전 상자 자리)에 있습니다."""
    rgb = np.full(shape + (3,), value, dtype=np.uint8)
    labels = np.zeros(shape, dtype=np.int32)
    labels[disk(shape, 50, 30, 25)] = 1
    labels[disk(shape, shape[1] // 2, shape[0] // 2, 30)] = 2
    labels[disk(shape, shape[1] - 60, shape[0] - 60, 30)] = 3
    rgb[labels > 0] = (196, 160, 104)
    return rgb, labels


def dark_bands(mask):
    """어두운 픽셀이 있는 행의 이어진 띠 [(첫 행, 끝 행)]."""
    rows = np.nonzero(mask.any(axis=1))[0]
    if rows.size == 0:
        return []
    out = [[rows[0], rows[0]]]
    for r in rows[1:]:
        if r <= out[-1][1] + 1:
            out[-1][1] = r
        else:
            out.append([r, r])
    return [tuple(b) for b in out]


def test_default_is_below_and_returns_photo_plus_margin():
    rgb, labels = grains()
    banner = [NO_SCALE, SUSPECT]
    info = {}
    out = draw_qa(rgb, labels, flags={2: ["split", qa.SUSPECT_FLAG]}, banner=banner, info=info)
    h = notice_height(labels.shape, banner)
    assert h > 0 and info["notice_area"] == "below" and info["notice_height"] == h
    assert out.shape == (labels.shape[0] + h, labels.shape[1], 3) and out.dtype == np.uint8
    same = draw_qa(rgb, labels, flags={2: ["split", qa.SUSPECT_FLAG]}, banner=banner, notice_area="below")
    assert np.array_equal(out, same)
    assert qa.NOTICE_AREAS == ("below", "overlay")


def test_top_rows_are_the_drawing_without_notices():
    """위쪽 H 행 = 안내 없이 그린 그림(범주 지도·윤곽·알약 포함). 예전 상자 자리의 1번 알약도 그 자리 그대로."""
    rgb, labels = grains()
    flags = {1: ["edge"], 2: ["split", qa.SUSPECT_FLAG]}
    excluded = [{"reason": "small", "bbox": [300, 20, 6, 6]}]
    cat = (labels > 0).astype(np.int32)
    kw = dict(flags=flags, excluded=excluded, category_labels=cat, category_names=["배경", "낟알"],
              category_colors={"낟알": (236, 224, 170)})
    plain, info = {}, {}
    ref = draw_qa(rgb, labels, info=plain, **kw)
    out = draw_qa(rgb, labels, banner=[NO_SCALE, MIDTONE, SUSPECT], info=info, **kw)
    H = labels.shape[0]
    assert ref.shape[0] > H                                        # 범주 이름만으로도 여백이 붙음
    assert out.shape[0] > ref.shape[0]                             # 주의 세 줄만큼 더 높음
    assert np.array_equal(out[:H], ref[:H])
    assert info["pills"] == plain["pills"] and info["pills_moved"] == 0
    # 상자가 없으므로 사진 위에 안내 글자를 쓰지 않습니다: 사진 부분에서 바뀐 픽셀은 범주·윤곽·알약뿐.
    bare = draw_qa(rgb, labels, flags=flags, excluded=excluded, notice_area="below")
    assert bare.shape == rgb.shape                                 # 안내가 없으면 (H, W, 3)


def test_margin_uses_tokens_rule_and_padding():
    rgb, labels = grains()
    info = {}
    out = draw_qa(rgb, labels, banner=[NO_SCALE], info=info)
    lay = qa._below_layout(labels.shape, [NO_SCALE])
    margin = out[labels.shape[0]:]
    assert margin.shape[0] == lay["height"] == info["notice_height"]
    assert np.all(margin[:lay["rule"]] == RULE)                    # 맨 위 나눔선 --separator
    body = margin[lay["rule"]:]
    assert np.all(body[:, :lay["pad_x"] - 1] == BG)                # 왼쪽 여백은 흰 바탕 그대로
    assert np.all(body[:lay["pad_y"] - 1] == BG)                   # 위 여백
    assert np.all(body[body.shape[0] - lay["pad_y"] + 1:] == BG)   # 아래 여백
    assert (np.all(body == BG, axis=2)).mean() > 0.8               # 대부분 흰 바탕
    assert (body[..., 0] < 100).sum() > 30                         # 어두운 글자
    # 노랑·주황·틸블루 없음: 모든 픽셀이 R == G, B - G 는 토큰의 푸른 기(0~5) 안.
    r, g, b = (margin[..., i].astype(int) for i in range(3))
    assert np.all(r == g) and np.all((b - g >= 0) & (b - g <= 5))


def test_label_is_semibold_and_reason_regular_and_no_font_under_11(monkeypatch):
    calls = []
    real = qa._font

    def spy(size, weight):
        calls.append((int(size), weight))
        return real(size, weight)

    qa._text_ink.cache_clear()
    qa._text_width.cache_clear()
    monkeypatch.setattr(qa, "_font", spy)
    rgb, labels = grains((60, 80))
    info = {}
    draw_qa(rgb, labels, banner=[NO_SCALE, SUSPECT], category_labels=(labels > 0).astype(np.int32),
            category_names=["배경", "낟알"], info=info)
    qa._text_ink.cache_clear()
    qa._text_width.cache_clear()
    f = info["notice_font_px"]
    assert f == qa.MIN_FONT_PX == 11
    assert (f, 600) in calls and (f, 400) in calls
    assert min(s for s, _ in calls) >= 11 and {w for _, w in calls} <= {400, 600}


@pytest.mark.parametrize("shape", [(300, 400), (1100, 1600), (3508, 2480), (4960, 7016), (14000, 9900)])
def test_margin_font_is_readable_after_preview_downscale(shape):
    """여백 글자 f = max(11, ceil(13 × 사진 긴 변 / 1200))(여백 높이는 넣지 않음, 검증 QA-R3-1·VR3-01).

    사진 긴 변 기준이라 사진만 1200 으로 줄이면 13 px 이상이고, 여백까지 붙인 그림을 1200 으로 줄이면
    13 × 사진 긴 변 / 그림 긴 변 px 입니다. 가로 사진(그림 긴 변 = 사진 너비)은 13 px 이상이고, 세로 사진은 여백
    몫만큼 조금 작습니다(실행값: 2480 × 3508 은 여백 339 px 로 12.17 px, 9900 × 14000 은 여백 1322 px 로 11.90 px.
    예전 식은 13 px 이었음). 어느 쪽도 DESIGN 3장의 하한 11 px 보다 큽니다. 줄이지 않는 작은 그림은 11 px 입니다.
    """
    p = notice_plan(shape, [NO_SCALE, SUSPECT], ["배유", "배"])
    total = (shape[0] + p["height"], shape[1])
    f = p["font_px"]
    assert f >= qa.MIN_FONT_PX
    assert f == max(qa.MIN_FONT_PX, math.ceil(qa.NOTICE_PREVIEW_FONT_PX * max(shape) / qa.NOTICE_PREVIEW_SIDE - 1e-9))
    scale = qa.NOTICE_PREVIEW_SIDE / float(max(total))
    if scale < 1.0:
        assert f * scale >= qa.NOTICE_PREVIEW_FONT_PX * max(shape) / float(max(total)) - 1e-9
        assert f * scale >= qa.MIN_FONT_PX
        if shape[1] >= total[0]:
            assert f * scale >= qa.NOTICE_PREVIEW_FONT_PX - 1e-9     # 가로 사진: 그림 긴 변 = 사진 너비
        else:
            assert p["height"] <= 0.10 * shape[0]                       # 세로 사진: 여백이 사진 높이의 10 % 아래
    else:
        assert f == qa.MIN_FONT_PX
    assert notice_height(shape, [NO_SCALE, SUSPECT], ["배유", "배"]) == p["height"]


def test_preview_of_a4_scan_keeps_notice_text_tall_enough():
    """2480 × 3508(300 dpi A4) 그림을 make_preview(1200)로 줄인 뒤 첫 주의 줄 글자 높이가 13 px 글자와 같은 정도."""
    shape = (3508, 2480)
    rgb = np.full(shape + (3,), 30, dtype=np.uint8)
    out = draw_qa(rgb, np.zeros(shape, dtype=np.int32), banner=[NO_SCALE, SUSPECT])
    small = make_preview(out, qa.NOTICE_PREVIEW_SIDE)
    top = int(round(shape[0] * small.shape[0] / float(out.shape[0])))
    margin = small[top + 2:]
    bands = dark_bands(margin[..., 0] < 128)
    assert len(bands) == 2                                         # 두 줄
    ink13 = (qa._text_ink(NO_SCALE, 13, 400)[0] > 128).any(axis=1).sum()
    assert bands[0][1] - bands[0][0] + 1 >= ink13 - 1


def test_long_line_wraps_between_words_without_clipping():
    """좁은 그림(너비 200)에 'I' 묶음 30 개짜리 줄: 줄을 여러 번 넘기고, 'I' 획은 하나도 잘리지 않습니다."""
    shape, n = (300, 200), 30
    line = " ".join(["III"] * n)
    rgb = np.full(shape + (3,), 128, dtype=np.uint8)
    info = {}
    out = draw_qa(rgb, np.zeros(shape, dtype=np.int32), banner=[line], info=info)
    lay = qa._below_layout(shape, [line])
    kinds = [k for k, _ in info["notice_rows"]]
    assert kinds[0] == "label" and kinds.count("cont") >= 2
    assert " ".join(t for _, t in info["notice_rows"]) == line     # 글을 하나도 버리지 않음
    for r in lay["rows"]:
        assert r["text_x"] + qa._text_width(r["text"], lay["font_px"], 400) <= shape[1] - lay["pad_x"]
    margin = out[shape[0]:]
    col = margin[..., 0] < 160
    col[:, :min(r["text_x"] for r in lay["rows"]) - 1] = False     # '주의' 라벨 칸을 뺌
    strokes = ndimage.label(col, structure=np.ones((3, 3), dtype=bool))[1]
    assert strokes == 3 * n
    # 한 단어가 너비보다 길면 글자 사이에서 넘깁니다.
    word = "가" * 60
    p = notice_plan(shape, [word])
    assert "".join(t for _, t in p["rows"]) == word and len(p["rows"]) >= 3


@pytest.mark.parametrize("shape", [(200, 300), (60, 200), (120, 120), (112, 400), (300, 450)])
def test_small_image_writes_every_caution_including_split_suspect(shape):
    """작은 영상에서도 주의를 접지 않습니다(OPINION-A: 분리 의심 줄이 '외 N건' 에 숨었음)."""
    banner = [NO_SCALE, MIDTONE, SUSPECT]
    info = {}
    rgb = np.full(shape + (3,), 128, dtype=np.uint8)
    out = draw_qa(rgb, np.zeros(shape, dtype=np.int32), banner=banner, info=info)
    assert info["hidden_cautions"] == 0 and info["notice_drawn"]
    rows = info["notice_rows"]
    assert "fold" not in [k for k, _ in rows]
    joined = []
    for kind, text in rows:
        if kind in ("label", "label_only"):
            joined.append(text)
        elif kind == "cont":
            joined[-1] = (joined[-1] + " " + text).strip()
    assert joined == banner
    assert out.shape[0] == shape[0] + notice_height(shape, banner)
    # 그린 여백의 어두운 글줄 수 = 줄 수
    margin = out[shape[0]:]
    assert len(dark_bands(margin[..., 0] < 128)) == len(rows)


def test_many_cautions_fold_but_keep_first_and_split_suspect_lines():
    many = [NO_SCALE] + ["주의 %d" % i for i in range(1, 13)] + [SUSPECT] + ["주의 끝 %d" % i for i in range(3)]
    p = notice_plan((1100, 1600), many)
    labels = [t for k, t in p["rows"] if k == "label"]
    cap = qa.NOTICE_BELOW_MAX_CAUTIONS
    assert len(labels) == cap - 1 and p["hidden"] == len(many) - (cap - 1)
    assert labels[0] == NO_SCALE and SUSPECT in labels             # 첫 주의와 분리 의심 줄은 남김
    assert labels == [t for t in many if t in labels]              # 받은 순서 그대로
    assert p["rows"][-1] == ("fold", qa.NOTICE_FOLD % p["hidden"])
    # 12 개까지는 하나도 접지 않습니다.
    p = notice_plan((200, 300), many[:cap])
    assert p["hidden"] == 0 and [k for k, _ in p["rows"]].count("label") == cap


def test_each_painted_category_has_a_name_row_and_unnamed_are_not_painted():
    shape = (400, 600)
    n = 30                                                          # NOTICE_BELOW_MAX_CATEGORIES(24) 보다 많음
    rgb = np.full(shape + (3,), 90, dtype=np.uint8)
    cat = np.zeros(shape, dtype=np.int32)
    for j in range(n):
        cat[10 + j * 12:10 + j * 12 + 8, 100:500] = j + 1
    names = ["배경"] + ["범주 %d" % j for j in range(n)]
    cols = {"범주 %d" % j: (40 + 6 * j, 200 - 4 * j, 120) for j in range(n)}
    info = {}
    out = draw_qa(rgb, np.zeros(shape, dtype=np.int32), category_labels=cat, category_names=names,
                  category_colors=cols, info=info)
    rows = info["notice_rows"]
    shown = [t for k, t in rows if k == "category"]
    cap = qa.NOTICE_BELOW_MAX_CATEGORIES
    assert len(shown) == cap - 1 and info["hidden_categories"] == n - (cap - 1)
    assert rows[-1] == ("category_fold", qa.CATEGORY_FOLD % info["hidden_categories"])
    for j in range(n):
        band = cat == j + 1
        name = "범주 %d" % j
        if name in shown:
            assert np.all(out[:shape[0]][band] == np.asarray(cols[name], dtype=np.uint8)), name
        else:
            assert np.all(out[:shape[0]][band] == 90), name            # 이름 없는 범주는 칠하지 않음
    # 표본색 네모: 범주 줄마다 하나, 가운데가 표본색이고 테두리는 --text.
    lay = qa._below_layout(shape, [], [(nm, cols[nm]) for nm in names[1:]])
    margin = out[shape[0]:]
    text_rgb = np.asarray(colors.hex_to_rgb(colors.TEXT), dtype=np.uint8)
    for r in lay["rows"]:
        if r["kind"] == "category":
            sx, sy, s = r["swatch"]
            assert tuple(margin[sy + s // 2, sx + s // 2]) == r["color"]
            assert np.all(margin[sy, sx:sx + s] == text_rgb) and np.all(margin[sy:sy + s, sx] == text_rgb)
    # 범주가 적으면 작은 영상에서도 모두 이름을 쓰고 모두 칠합니다.
    small = (120, 160)
    cat2 = np.zeros(small, dtype=np.int32)
    for j in range(3):
        cat2[20 + j * 20:30 + j * 20, 20:140] = j + 1
    info = {}
    long_name = "아주아주긴범주이름입니다정말로길어요끝까지보이나요"
    out = draw_qa(np.full(small + (3,), 90, dtype=np.uint8), np.zeros(small, dtype=np.int32), category_labels=cat2,
                  category_names=["배경", "배유", "배", long_name], info=info,
                  category_colors={"배유": (220, 190, 60), "배": (255, 230, 100), long_name: (90, 70, 40)})
    assert info["hidden_categories"] == 0 and len([k for k, _ in info["notice_rows"] if k == "category"]) == 3
    assert "".join(t for k, t in info["notice_rows"] if k in ("category", "category_cont"))[-len(long_name):] \
        == long_name                                                # 긴 이름도 줄을 넘겨 끝까지 씀
    assert not np.any(np.all(out[:small[0]][cat2 > 0] == 90, axis=1))


def test_no_notice_keeps_photo_shape_and_zero_alpha_writes_no_category():
    rgb, labels = grains()
    info = {}
    out = draw_qa(rgb, labels, info=info)
    assert out.shape == rgb.shape and info["notice_height"] == 0 and info["notice_rows"] == []
    assert notice_height(labels.shape) == 0 and notice_height(labels.shape, [], []) == 0
    cat = (labels > 0).astype(np.int32)
    out = draw_qa(rgb, labels, category_labels=cat, category_names=["배경", "낟알"], alpha=0.0, info=info)
    assert out.shape == rgb.shape and info["notice_rows"] == []


def test_bad_notice_area_or_info_is_refused():
    rgb, labels = grains()
    for bad in ("top", "Below", "", None, 1):
        with pytest.raises(ValueError) as err:
            draw_qa(rgb, labels, banner=NO_SCALE, notice_area=bad)
        assert "below" in str(err.value) and "overlay" in str(err.value)
        with pytest.raises(ValueError):
            notice_plan(labels.shape, NO_SCALE, notice_area=bad)
    with pytest.raises(ValueError):
        draw_qa(rgb, labels, info=[])


def test_too_narrow_image_reports_notice_not_drawn():
    """너비가 글자 하나보다 좁으면 여백을 붙이지 않고 'notice_drawn' False 로 알립니다(범주도 칠하지 않음)."""
    shape = (200, 10)
    rgb = np.full(shape + (3,), 90, dtype=np.uint8)
    cat = np.ones(shape, dtype=np.int32)
    info = {}
    out = draw_qa(rgb, np.zeros(shape, dtype=np.int32), banner=NO_SCALE, category_labels=cat,
                  category_names=["배경", "배유"], category_colors={"배유": (220, 190, 60)}, info=info)
    assert out.shape == rgb.shape and info["notice_drawn"] is False
    assert np.array_equal(out, rgb)
    assert notice_plan(shape, NO_SCALE, ["배유"])["drawn"] is False


@pytest.mark.parametrize("notice_area", ["below", "overlay"])
def test_notice_plan_matches_draw_qa(notice_area):
    for shape in [(200, 300), (1100, 1600), (60, 200)]:
        rgb = np.full(shape + (3,), 90, dtype=np.uint8)
        cat = np.zeros(shape, dtype=np.int32)
        cat[shape[0] // 2:, :] = 1
        cat[shape[0] // 2:, :shape[1] // 3] = 2
        banner = [NO_SCALE, SUSPECT]
        info = {}
        out = draw_qa(rgb, np.zeros(shape, dtype=np.int32), banner=banner, category_labels=cat,
                      category_names=["배경", "배유", "배"], notice_area=notice_area, info=info)
        p = notice_plan(shape, banner, ["배유", "배"], notice_area)
        assert p["rows"] == info["notice_rows"] and p["drawn"] == info["notice_drawn"]
        assert p["height"] == info["notice_height"] == out.shape[0] - shape[0]
        assert p["box"] == info["notice_box"] and p["hidden"] == info["hidden_cautions"]
        assert p["hidden_categories"] == info["hidden_categories"] and p["font_px"] == info["notice_font_px"]
