"""plantimg.qa.draw_qa 의 주의 줄(banner)과 범주 이름 줄이 길거나 많을 때(왼쪽 위 안내 상자).

- 영상 너비를 넘는 줄은 잘리지 않아야 합니다(글자를 줄이고, 그래도 넘치면 단어 사이에서 줄을 나눔).
- 주의 줄이 많으면 BANNER_MAX_LINES 줄까지만 쓰고 마지막 줄을 '외 N건'(NOTICE_FOLD)으로 써서 물체 번호를 너무
  가리지 않습니다. N 은 그림에 쓰지 못한 주의 수입니다. 첫 주의('축척 없음' 이 오는 자리)는 언제나 남깁니다
  (너무 길면 끝을 '…' 로 줄임).
- 범주 이름 줄과 주의 줄을 합친 상자는 영상 높이의 BANNER_MAX_HEIGHT_FRACTION 안에 둡니다. 범주 이름 줄을
  둘째 주의 줄보다 먼저 잡고(칠한 색마다 이름이 있어야 함, DESIGN 1장·2.4), 그래도 넘치면 범주 이름을
  CATEGORY_FOLD('외 N개 범주는 칠하지 않았습니다')로 접고 그 범주는 칠하지 않습니다(검증 QA-4).
- 접은 줄('외 N건', CATEGORY_FOLD)은 숨긴 것이 있으면 언제나 보입니다(3차 검증 NEW-3: 작은 영상에서 접은 줄이
  말없이 빠졌음). 첫 주의 + 접은 줄 + 범주 줄(또는 범주 접은 줄)이 높이 비율 안에 들지 않으면 그 줄들이 들어갈
  만큼만 상자를 키웁니다. 좁은 영상에서는 여백을 줄인 배치(tight)로 다시 해 보고, 그래도 영상 안에 들지 않을
  때만 상자를 그리지 않으며 'drawn' False 로 알립니다(그때는 범주도 칠하지 않음).
- 상자는 언제나 영상 안에 들고 글자가 잘리지 않습니다(검증 QA-5).

'잘리지 않음'의 판정은 정의에서 옵니다. 글자 'I' 는 획 하나짜리 글자이므로, 검정 바탕에 'I' 를 n 개 쓰면 이유 글
칸(줄마다 앞에 붙는 '주의' 라벨 오른쪽)의 흰 글자 픽셀 8-연결 덩어리가 n 개여야 합니다(영상 밖으로 나간 글자는
세어지지 않음). 검정 바탕에서는 상자 바탕도 0 × 0.4 = 0 이라 글자만 밝습니다. 줄 수는 밝은 픽셀이 있는 행이
끊기지 않고 이어진 띠의 수입니다.
"""

import numpy as np
import pytest
from scipy import ndimage

from plantimg import qa
from plantimg.qa import BANNER_MAX_HEIGHT_FRACTION, BANNER_MAX_LINES, draw_qa, qa_style


def ink(img):
    """검정 바탕에서 흰 글자가 칠한 픽셀."""
    return img[..., 0] > 64


def glyph_count(mask):
    return ndimage.label(mask, structure=np.ones((3, 3), dtype=bool))[1]


def bands(mask):
    """밝은 픽셀이 있는 행의 이어진 띠: [(첫 행, 끝 행), ...]."""
    rows = np.nonzero(mask.any(axis=1))[0]
    if rows.size == 0:
        return []
    out = [[rows[0], rows[0]]]
    for r in rows[1:]:
        if r == out[-1][1] + 1:
            out[-1][1] = r
        else:
            out.append([r, r])
    return [tuple(b) for b in out]


def draw(shape, banner):
    rgb = np.zeros(shape + (3,), dtype=np.uint8)
    return draw_qa(rgb, np.zeros(shape, dtype=np.int32), banner=banner, notice_area="overlay")


def reason_column(mask, lay):
    """'주의' 라벨을 뺀 이유 글 칸(text_x 왼쪽 1 px 여유부터)만 남깁니다."""
    out = mask.copy()
    out[:, :min(r["text_x"] for r in lay["rows"]) - 1] = False
    return out


def texts(lay):
    return [t for t, _, _ in lay["lines"]]


def font_limits(shape):
    h0 = qa_style(shape, None)["text_height"]
    f0 = max(qa.MIN_FONT_PX, int(np.floor(h0 + 0.5)))
    f_min = min(f0, max(qa.MIN_FONT_PX, int(np.floor(h0 * qa.BANNER_MIN_SCALE + 0.5))))
    return f0, f_min


def test_long_line_is_shrunk_to_fit_width_not_cut():
    # 2000 × 500: 기본 글자 50 px 에서 'I' 60 개(+ '주의' 라벨)는 너비 500 을 넘습니다.
    shape = (2000, 500)
    line = "I" * 60
    lay = qa._banner_layout(shape, [line])
    m = ink(draw(shape, line))
    col = reason_column(m, lay)
    assert glyph_count(col) == 60                  # 글자가 하나도 잘리지 않음
    assert len(bands(col)) == 1                    # 줄이 들어가면 나누지 않고 글자만 줄임
    assert [r["kind"] for r in lay["rows"]] == ["label"]
    xs = np.nonzero(m)[1]
    assert xs.max() < lay["box"][2] <= shape[1] - lay["margin"]
    f0, f_min = font_limits(shape)
    assert f_min <= lay["font_px"] < f0            # 기본 크기보다 작고 하한(MIN_FONT_PX 이상) 이상


def test_line_too_long_even_at_minimum_size_is_wrapped_between_words():
    # 3000 × 300: 하한 크기(30 px)에서도 59 글자는 너비를 넘으므로 단어 사이에서 나눕니다.
    shape = (3000, 300)
    words = ["IIIII"] * 10
    lay = qa._banner_layout(shape, [" ".join(words)])
    m = reason_column(ink(draw(shape, " ".join(words))), lay)
    assert glyph_count(m) == 50                    # 모든 글자가 보임
    b = bands(m)
    assert 2 <= len(b) <= BANNER_MAX_LINES
    assert lay["font_px"] == font_limits(shape)[1]
    assert " ".join(texts(lay)).split() == words   # 단어를 쪼개지 않고 순서대로
    assert lay["hidden"] == 0
    # 이어지는 줄에는 '주의' 라벨을 다시 붙이지 않고 같은 칸에 들여 씁니다.
    kinds = [r["kind"] for r in lay["rows"]]
    assert kinds[0] == "label" and set(kinds[1:]) == {"cont"}
    assert len({r["text_x"] for r in lay["rows"]}) == 1
    assert ["label_x" in r for r in lay["rows"]] == [True] + [False] * (len(kinds) - 1)


def test_single_word_longer_than_width_is_split_between_characters():
    shape = (3000, 300)
    lay = qa._banner_layout(shape, ["I" * 60])
    m = reason_column(ink(draw(shape, "I" * 60)), lay)
    assert glyph_count(m) == 60
    assert len(bands(m)) >= 2
    assert "".join(texts(lay)) == "I" * 60


@pytest.mark.parametrize("n_lines", [5, 7, 12])
def test_many_lines_are_capped_with_hidden_count(n_lines):
    shape = (1100, 1600)
    lines = ["LINE %d" % (i + 1) for i in range(n_lines)]
    lay = qa._banner_layout(shape, lines)
    b = bands(reason_column(ink(draw(shape, lines)), lay))
    assert len(b) == BANNER_MAX_LINES
    keep = BANNER_MAX_LINES - 1
    assert texts(lay) == lines[:keep] + [qa.NOTICE_FOLD % (n_lines - keep)]
    assert texts(lay)[-1] == "외 %d건" % (n_lines - keep)
    assert lay["hidden"] == n_lines - keep
    assert [r["kind"] for r in lay["rows"]] == ["label"] * keep + ["fold"]   # '외 N건' 줄에는 '주의' 라벨 없음
    # 안내 상자는 영상 높이의 BANNER_MAX_HEIGHT_FRACTION 안(물체 번호를 너무 가리지 않게)
    assert b[-1][1] < lay["box"][3] <= BANNER_MAX_HEIGHT_FRACTION * shape[0]


def test_up_to_max_lines_are_all_written():
    shape = (1100, 1600)
    lines = ["LINE %d" % (i + 1) for i in range(BANNER_MAX_LINES)]
    lay = qa._banner_layout(shape, lines)
    assert len(bands(reason_column(ink(draw(shape, lines)), lay))) == BANNER_MAX_LINES
    assert lay["hidden"] == 0 and texts(lay) == lines


def test_wrapped_and_capped_counts_hidden_entries():
    # 3000 × 300 의 하한 크기(30 px)에서 'IIIII' 단어는 한 줄에 몇 개까지 들어가는지 먼저 봅니다.
    shape = (3000, 300)
    per_line = len(qa._banner_layout(shape, [" ".join(["IIIII"] * 10)])["lines"][0][0].split())
    assert per_line >= 2
    # 첫 주의가 (상한 - 1) 줄 안에 다 들어가면: 첫 주의는 다 보이고 뒤의 두 주의가 '외 2건' 으로 접힙니다.
    n_words = per_line * (BANNER_MAX_LINES - 1)
    lines = [" ".join(["IIIII"] * n_words), "SECOND", "THIRD"]
    lay = qa._banner_layout(shape, lines)
    t = texts(lay)
    assert len(t) == BANNER_MAX_LINES
    assert " ".join(t[:-1]).split() == ["IIIII"] * n_words
    assert t[-1] == "외 2건" and lay["hidden"] == 2
    # 첫 주의가 (상한 - 1) 줄을 넘으면: 첫 주의는 (상한 - 1) 줄로 줄이고 끝에 '…' 를 붙여 남깁니다.
    # '외 N건' 은 그림에 쓰지 못한 다른 주의 수이므로 여전히 2 입니다.
    lines = [" ".join(["IIIII"] * (n_words + 1)), "SECOND", "THIRD"]
    lay = qa._banner_layout(shape, lines)
    t = texts(lay)
    assert len(t) == BANNER_MAX_LINES
    assert " ".join(t[:-2]).split() == ["IIIII"] * (per_line * (BANNER_MAX_LINES - 2))
    assert t[-2].endswith("…") and t[-2].startswith("IIIII")
    assert t[-1] == "외 2건" and lay["hidden"] == 2
    # 줄인 줄도 상자 너비 안에 듭니다.
    m = reason_column(ink(draw(shape, lines)), lay)
    assert np.nonzero(m)[1].max() < lay["box"][2]


def test_first_caution_is_always_kept_on_a_small_image():
    """작은 영상(200 × 300)에서는 주의가 두 줄밖에 안 들어가도 첫 주의는 남고 나머지가 '외 N건' 으로 접힙니다."""
    shape = (200, 300)
    lines = ["축척 없음: 길이·면적이 px 단위입니다", "가장자리에 닿은 물체 2개는 길이가 짧게 잴 수 있습니다",
             "분리 의심 1개(?)"]
    lay = qa._banner_layout(shape, lines)
    assert lay["font_px"] == qa.MIN_FONT_PX
    assert [(r["kind"], r["text"]) for r in lay["rows"]] == [("label", lines[0]), ("fold", "외 2건")]
    assert lay["hidden"] == 2
    assert lay["box"][3] <= BANNER_MAX_HEIGHT_FRACTION * shape[0]
    # 첫 주의가 한 줄에 들지 않을 만큼 길면 끝을 '…' 로 줄여 한 줄로 남깁니다.
    long_first = "축척 없음: " + "길이와 면적이 모두 px 단위로 나옵니다 " * 6
    lay = qa._banner_layout(shape, [long_first] + lines[1:])
    rows = [(r["kind"], r["text"]) for r in lay["rows"]]
    assert [k for k, _ in rows] == ["label", "fold"]
    assert rows[0][1].startswith("축척 없음:") and rows[0][1].endswith("…")
    assert rows[1][1] == "외 2건" and lay["hidden"] == 2
    out = draw(shape, [long_first] + lines[1:])
    assert np.nonzero(ink(out))[1].max() < lay["box"][2] <= shape[1]
    # 주의가 하나뿐이면 접을 것이 없으므로, 길면 들어가는 줄 수만큼 쓰고 마지막 줄 끝을 '…' 로 줄입니다.
    lay = qa._banner_layout(shape, [long_first])
    assert [r["kind"] for r in lay["rows"]] == ["label", "cont"]
    assert lay["rows"][-1]["text"].endswith("…") and lay["hidden"] == 0


def test_category_rows_fold_within_max_height_fraction():
    shape = (1100, 1600)
    cats = [("범주 %d" % i, (10 * i, 100, 200)) for i in range(20)]
    lay = qa._notice_layout(shape, ["축척 없음: 길이·면적이 px 단위입니다"], cats)
    kinds = [r["kind"] for r in lay["rows"]]
    shown = kinds.count("category")
    assert kinds[0] == "label" and kinds[-1] == "category_fold"
    assert lay["rows"][-1]["text"] == "외 %d개 범주는 칠하지 않았습니다" % lay["hidden_categories"]
    assert shown + lay["hidden_categories"] == len(cats)
    assert [r["text"] for r in lay["rows"] if r["kind"] == "category"] == [n for n, _ in cats[:shown]]
    assert lay["box"][3] <= BANNER_MAX_HEIGHT_FRACTION * shape[0]
    # 그린 그림: 상자 밖은 검정 그대로이고, 표본색 네모가 범주마다 하나씩 보입니다.
    rgb = np.zeros(shape + (3,), dtype=np.uint8)
    qa._draw_notice(rgb, lay)
    x0, y0, x1, y1 = lay["box"]
    outside = np.ones(shape, dtype=bool)
    outside[y0:y1, x0:x1] = False
    assert not rgb[outside].any()
    for row in lay["rows"]:
        if row["kind"] == "category":
            sx, sy, s = row["swatch"]
            c = s // 2
            assert tuple(rgb[sy + c, sx + c]) == row["color"]
    # 주의가 많고 범주도 많으면: 첫 주의 한 줄과 '외 N건' 줄을 꼭 남기고(NEW-3) 나머지 자리는 범주 이름에 줍니다
    # (둘째 주의 줄보다 먼저).
    lay = qa._notice_layout(shape, ["주의 %d" % i for i in range(6)], cats)
    kinds = [r["kind"] for r in lay["rows"]]
    assert kinds[:2] == ["label", "fold"] and kinds[1:].count("label") == 0
    assert lay["rows"][1]["text"] == qa.NOTICE_FOLD % 5 and lay["hidden"] == 5
    assert kinds.count("category") >= 2 and kinds[-1] == "category_fold"
    assert lay["box"][3] <= BANNER_MAX_HEIGHT_FRACTION * shape[0]
    # 범주가 모두 들어가면 주의 줄은 남은 자리(BANNER_MAX_LINES 까지)를 씁니다.
    lay = qa._notice_layout(shape, ["주의 %d" % i for i in range(6)], cats[:3])
    kinds = [r["kind"] for r in lay["rows"]]
    assert kinds == ["label"] * (BANNER_MAX_LINES - 1) + ["fold"] + ["category"] * 3
    assert lay["hidden_categories"] == 0 and lay["shown_categories"] == [0, 1, 2]


def test_typical_scan_keeps_no_scale_banner_unchanged_in_size():
    """흔한 경우(짧은 한 줄, 넓은 영상)는 기본 크기 그대로 한 줄입니다(한국어·예전 영문 모두)."""
    shape = (1100, 1600)
    for line in ("축척 없음: 길이·면적이 px 단위입니다", "NO SCALE - values in px"):
        lay = qa._banner_layout(shape, [line])
        assert lay["font_px"] == qa_style(shape, None)["font_px"] == 40
        assert texts(lay) == [line]
        assert lay["box"][3] <= qa.BANNER_TARGET_HEIGHT_FRACTION * shape[0]


def test_several_lines_shrink_to_target_height_fraction():
    """줄이 여러 개이면 상자가 영상 높이의 BANNER_TARGET_HEIGHT_FRACTION 안에 들도록 글자를 줄입니다(하한까지)."""
    target = qa.BANNER_TARGET_HEIGHT_FRACTION
    assert 0 < target < BANNER_MAX_HEIGHT_FRACTION
    shape = (1100, 1600)
    lines = ["흐린 테두리의 중간색이 범주 2 로 들어갔을 수 있습니다", "분리 의심 2개(?)",
             "축척 없음: 길이·면적이 px 단위입니다"]
    lay = qa._banner_layout(shape, lines)
    b = bands(reason_column(ink(draw(shape, lines)), lay))
    assert len(b) == 3
    assert lay["font_px"] < qa_style(shape, None)["font_px"]
    assert b[-1][1] < lay["box"][3] <= target * shape[0]                 # 그린 픽셀과 상자로 확인
    # 9900 × 14000(1200 dpi A4)은 그리지 않고 배치 규칙으로 확인합니다.
    big = (14000, 9900)
    f0, f_min = font_limits(big)
    for n in (3, 4):
        lay = qa._banner_layout(big, lines[:n] + ["둘째 낟알 줄"] * (n - 3))
        assert len(lay["lines"]) == n and lay["hidden"] == 0
        assert lay["box"][3] <= target * big[0]
        assert f_min <= lay["font_px"] <= f0


# ---------------------------------------------------------------------------
# 검증 QA-4 회귀: 칠한 범주 색에는 언제나 이름이 있습니다.
# ---------------------------------------------------------------------------

FIVE = ["축척 없음: 길이·면적이 px 단위입니다", "흐린 테두리가 '배' 범주로 잡힐 수 있습니다",
        "흐린 테두리가 '배배배배배배배배배배배배배배배…' 범주로 잡힐 수 있습니다",
        "분리 조각 3개는 낟알이 아닐 수 있습니다(번호 옆 ?)", "흐린 테두리가 '옅은조직' 범주로 잡힐 수 있습니다"]
CATS = [("배유", (220, 190, 60)), ("배", (255, 230, 100)), ("아주아주긴범주이름입니다정말로길어요끝까지보이나요", (90, 70, 40))]


def category_picture(shape, banner, cats):
    """회색 바탕에 범주마다 띠 하나를 둔 범주 지도와 그 그림."""
    rgb = np.full(shape + (3,), 90, dtype=np.uint8)
    cat = np.zeros(shape, dtype=np.int32)
    h, w = shape
    for j in range(len(cats)):
        cat[h // 2 + j * 4:h // 2 + j * 4 + 3, w // 4:3 * w // 4] = j + 1
    names = ["배경"] + [n for n, _ in cats]
    out = draw_qa(rgb, np.zeros(shape, dtype=np.int32), banner=banner, category_labels=cat, category_names=names,
                  category_colors=dict(cats), notice_area="overlay")
    return rgb, cat, out


@pytest.mark.parametrize("shape, n_banner", [((200, 300), 5), ((300, 120), 1), ((400, 600), 5), ((1100, 1600), 5)])
def test_every_painted_category_has_a_name_row(shape, n_banner):
    lay = qa._notice_layout(shape, FIVE[:n_banner], CATS)
    rgb, cat, out = category_picture(shape, FIVE[:n_banner], CATS)
    rows = {r["category_index"]: r["text"] for r in lay["rows"] if r["kind"] == "category"}
    assert sorted(rows) == lay["shown_categories"]
    for j, text in rows.items():                       # 이름 그대로이거나 끝을 '…' 로 줄인 이름
        name = CATS[j][0]
        assert text == name or (text.endswith("…") and name.startswith(text[:-1]))
    for j, (name, colour) in enumerate(CATS):
        band = cat == j + 1
        painted = np.all(out[band] == np.asarray(colour, dtype=np.uint8), axis=1).all()
        untouched = np.array_equal(out[band], rgb[band])
        if j in lay["shown_categories"]:
            assert painted, name                       # 이름이 있는 범주만 칠합니다
        else:
            assert untouched, name                     # 이름을 쓰지 못한 범주는 칠하지 않습니다
    assert len(lay["shown_categories"]) + lay["hidden_categories"] == len(CATS)
    # 접은 줄은 숨긴 것이 있으면 언제나 있습니다(NEW-3). 범주 접은 줄은 좁으면 단어 사이에서 여러 줄로 나눕니다.
    folds = [r["text"] for r in lay["rows"] if r["kind"] == "category_fold"]
    if lay["hidden_categories"]:
        assert " ".join(folds) == qa.CATEGORY_FOLD % lay["hidden_categories"]
    else:
        assert folds == []
    kinds = [r["kind"] for r in lay["rows"]]
    assert kinds.count("label") + lay["hidden"] == n_banner
    if lay["hidden"]:
        assert [r["text"] for r in lay["rows"] if r["kind"] == "fold"] == [qa.NOTICE_FOLD % lay["hidden"]]
    # 범주 이름 줄은 둘째 주의 줄보다 먼저 잡습니다: 범주가 다 들어가지 않았으면 주의는 첫 주의 한 줄뿐입니다.
    if lay["hidden_categories"]:
        assert kinds.count("label") + kinds.count("cont") == 1
    # 그린 그림에도 줄마다 글이 있습니다(접은 줄 포함). 회색 바탕 90 → 상자 바탕 36, 글자는 그보다 밝습니다.
    x0, y0, x1, y1 = lay["box"]
    lit = out[y0:y1, x0:x1].max(axis=2) > 150
    assert len(bands(lit)) == len(lay["rows"])


def test_small_image_keeps_first_caution_fold_row_and_category_name():
    """200 × 300, 주의 5개 + 범주 1개: '축척 없음' 줄, '외 4건' 줄, 범주 이름 줄을 모두 씁니다. 예전(검증 QA-4
    뒤)에는 '외 4건' 줄을 말없이 빼서 주의가 더 있다는 것을 알 수 없었습니다(3차 검증 NEW-3). 세 줄은 꼭 써야
    하는 줄이라 상자가 높이의 25 % 를 넘어도 그 세 줄만큼만 키웁니다."""
    shape = (200, 300)
    lay = qa._notice_layout(shape, FIVE, CATS[:1])
    assert [(r["kind"], r["text"]) for r in lay["rows"]] == [("label", FIVE[0]), ("fold", "외 4건"),
                                                             ("category", "배유")]
    assert lay["hidden"] == 4 and lay["drawn"] and lay["box"][3] <= shape[0]
    two_rows = lay["margin"] + 2 * lay["pad_y"] + 2 * lay["pitch"]
    assert two_rows <= BANNER_MAX_HEIGHT_FRACTION * shape[0] < lay["box"][3]


# ---------------------------------------------------------------------------
# 검증 QA-5 회귀: 상자는 높이 25 % 와 영상 안에 들고, 글자가 잘리지 않습니다.
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("shape", [(200, 300), (200, 60), (60, 200), (300, 120), (120, 300), (150, 150), (40, 300),
                                   (1100, 1600)])
@pytest.mark.parametrize("n_banner, n_cats", [(5, 3), (1, 3), (1, 0), (0, 3)])
def test_notice_box_stays_inside_image_and_height_fraction(shape, n_banner, n_cats):
    lay = qa._notice_layout(shape, FIVE[:n_banner], CATS[:n_cats])
    h, w = shape
    if lay["box"] is None:
        # 상자를 그리지 않는 것은 여백을 줄인 배치(tight)로도 꼭 써야 하는 줄이 영상 안에 들지 않을 때뿐이고,
        # 그때는 'drawn' False 로 알리며 아무 줄도 쓰지 않습니다(숨긴 수는 받은 수 그대로).
        assert lay["rows"] == [] and lay["drawn"] is False and lay["tight"] is True
        assert lay["hidden"] == n_banner and lay["hidden_categories"] == n_cats
        assert lay["shown_categories"] == []
        return
    assert lay["drawn"] is True
    x0, y0, x1, y1 = lay["box"]
    assert 0 <= x0 < x1 <= w - lay["margin"] and 0 <= y0 < y1 <= h
    kinds = [r["kind"] for r in lay["rows"]]
    # 접은 줄은 숨긴 것이 있으면 언제나 있습니다(NEW-3).
    assert kinds.count("label") + lay["hidden"] == n_banner
    if lay["hidden"]:
        assert [r["text"] for r in lay["rows"] if r["kind"] == "fold"] == [qa.NOTICE_FOLD % lay["hidden"]]
    folds = [r["text"] for r in lay["rows"] if r["kind"] == "category_fold"]
    assert " ".join(folds) == (qa.CATEGORY_FOLD % lay["hidden_categories"] if lay["hidden_categories"] else "")
    assert len(lay["shown_categories"]) + lay["hidden_categories"] == n_cats
    if y1 > BANNER_MAX_HEIGHT_FRACTION * h:
        # 높이 비율을 넘는 것은 꼭 써야 하는 줄 때문일 때뿐입니다: 주의는 첫 주의 한 줄(줄 나눔 없음)이고,
        # 범주 이름 줄이 있으면 범주를 하나도 접지 않은 경우입니다(이름 줄 수 ≤ 접은 줄을 쓸 때의 줄 수).
        assert kinds.count("label") <= 1 and "cont" not in kinds
        if "category" in kinds:
            assert lay["hidden_categories"] == 0
    # 줄마다 글이 상자 안(오른쪽 여백 안)에서 끝납니다.
    for r in lay["rows"]:
        assert r["text_x"] + qa._text_width(r["text"], lay["font_px"], 400) <= x1 - lay["pad_x"]
    # 그린 그림: 검정 바탕에서 밝은 글자 픽셀은 모두 상자 안에 있고, 줄 수만큼의 글줄이 보입니다.
    rgb = np.zeros(shape + (3,), dtype=np.uint8)
    qa._draw_notice(rgb, lay)
    lit = ink(rgb)
    outside = np.ones(shape, dtype=bool)
    outside[y0:y1, x0:x1] = False
    assert not lit[outside].any()
    assert len(bands(lit)) == len(lay["rows"])
