"""QA 그림이 docs/DESIGN.md 의 규칙을 지키는지(2.4 '사진 위에 그리는 표시', 1장, 2.2, 3장).

- 새 색을 들이지 않습니다: 회색 사진 위에 그린 모든 표시(윤곽, 점선, 알약, 안내 상자, 뺀 물체)는 흰·검 사이의
  무채색입니다. 노랑·주황·틸블루가 나오지 않습니다. 표본색으로 칠한 곳은 표본색에 흰·검을 섞은 값뿐입니다
  (채널 크기 순서가 표본색과 같음).
- 그림 안 글자는 11 px(MIN_FONT_PX)보다 작게 쓰지 않고, 굵기는 400·600 두 가지뿐입니다(3장).
- 글꼴은 프로그램 묶음 안의 Pretendard 두 파일이고, 배치 엔진은 BASIC 입니다(인터넷 없이, 어느 PC 에서나 같게).
- 흰 사진 위 번호 알약의 대비는 5.7:1 이상입니다(바탕 102, 글자 255).
- 같은 글·크기는 한 번만 그립니다(큰 영상에서 같은 번호 꼴을 되풀이해 그리지 않게).
"""

import ast
import math
import os

import numpy as np
import pytest
from PIL import ImageFont

from plantimg import colors, qa
from plantimg.qa import draw_qa

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def disk(shape, cx, cy, r):
    yy, xx = np.mgrid[0:shape[0], 0:shape[1]]
    return (xx + 0.5 - cx) ** 2 + (yy + 0.5 - cy) ** 2 <= r * r


def busy_scene(shape=(600, 800), value=128):
    """회색 사진에 보통 물체, 주의 물체(분리·테두리), 분리 의심, 뺀 물체 둘."""
    rgb = np.full(shape + (3,), value, dtype=np.uint8)
    labels = np.zeros(shape, dtype=np.int32)
    labels[disk(shape, 300, 300, 40)] = 1
    labels[disk(shape, 450, 300, 40)] = 2
    labels[disk(shape, 600, 450, 40)] = 3
    labels[0:60, 700:760] = 4                     # 영상 위끝에 닿음
    flags = {2: ["split"], 3: ["split", qa.SUSPECT_FLAG], 4: ["edge"]}
    excluded = [{"reason": "edge", "bbox": [0, 500, 50, 60]}, {"reason": "small", "bbox": [200, 480, 8, 8]}]
    banner = ["축척 없음: 길이·면적이 px 단위입니다", "분리 의심 1개(?)"]
    return rgb, labels, flags, excluded, banner


def on_token_blend(pixels, tokens):
    """각 픽셀이 흰 바탕(--bg)과 토큰 색 하나를 섞은 값(글자 가장자리의 부드러운 경계 포함)인지. 허용 오차 1."""
    px = pixels.reshape(-1, 3).astype(np.float64)
    ok = np.zeros(len(px), dtype=bool)
    bg = np.asarray(colors.hex_to_rgb(colors.BG), dtype=np.float64)
    for token in tokens:
        c = np.asarray(colors.hex_to_rgb(token), dtype=np.float64)
        a = np.clip((bg[0] - px[:, 0]) / (bg[0] - c[0]), 0.0, 1.0)      # 섞은 비율(빨강 채널로 셈)
        expect = bg[None, :] * (1.0 - a[:, None]) + c[None, :] * a[:, None]
        ok |= np.all(np.abs(px - expect) <= 1.0 + 1e-9, axis=1)
    return ok


@pytest.mark.parametrize("notice_area", ["overlay", "below"])
@pytest.mark.parametrize("numbers", [True, False])
def test_marks_on_grey_photo_are_achromatic(numbers, notice_area):
    rgb, labels, flags, excluded, banner = busy_scene()
    out = draw_qa(rgb, labels, numbers=numbers, flags=flags, excluded=excluded, banner=banner, notice_area=notice_area)
    if notice_area == "below":
        # 사진 아래 여백: 화면 토큰(--bg 바탕, --text 글자, --separator 나눔선)만 씁니다. 노랑·주황·틸블루 없음.
        assert out.shape[0] > rgb.shape[0]
        margin = out[rgb.shape[0]:]
        assert on_token_blend(margin, (colors.TEXT, colors.TEXT_SECONDARY, colors.SEPARATOR)).all()
        assert (margin[..., 0] <= 100).sum() > 50                       # 어두운 글자가 실제로 쓰였습니다
        assert np.all(margin[0] == np.asarray(colors.hex_to_rgb(colors.SEPARATOR), dtype=np.uint8))
        out = out[:rgb.shape[0]]
    changed = np.any(out != rgb, axis=2)
    assert changed.sum() > 1000
    assert np.all(out[..., 0] == out[..., 1]) and np.all(out[..., 1] == out[..., 2])
    # 흰색(255)과 검정 60 % 바탕(128 → 51)이 실제로 쓰였습니다.
    assert (out[..., 0] == 255).any() and (out[..., 0] == 51).any()


def test_sample_colour_map_only_mixes_sample_with_white_and_black():
    rgb, labels, flags, excluded, banner = busy_scene()
    sample = (30, 90, 200)                        # 파랑 표본(B > G > R)
    cat = np.zeros(labels.shape, dtype=np.int32)
    cat[:, 400:] = 1                              # 영상 오른쪽 절반을 한 범주로
    out = draw_qa(rgb, labels, flags=flags, excluded=excluded, banner=banner, category_labels=cat,
                  category_names=["배경", "잎"], category_colors={"잎": sample})
    r, g, b = (out[..., i].astype(np.int16) for i in range(3))
    grey = (r == g) & (g == b)
    ordered = (b >= g) & (g >= r)                 # 표본색에 흰·검을 섞어도 채널 크기 순서는 그대로
    assert np.all(grey | ordered)
    assert not np.any((r > b + 8) & (g > b + 8))  # 노랑·주황 계열(빨강·초록이 파랑보다 큼) 없음
    assert (np.all(out == np.asarray(sample, dtype=np.uint8), axis=2)).sum() > 10000
    accent = np.asarray(colors.hex_to_rgb(colors.ACCENT), dtype=np.uint8)
    assert not np.all(out == accent, axis=2).any()


def test_qa_module_takes_colours_only_from_photo_constants():
    """qa.py 는 plantimg.colors 의 사진용 상수(PHOTO_*)와, 사진 아래 여백('below')에 쓰는 화면 토큰 넷(--bg,
    --text, --text-secondary, --separator)만 씁니다. 틸블루(선택 표시·강조색)와 영역 표시 색은 쓰지 않습니다."""
    path = os.path.join(ROOT, "plantimg", "qa.py")
    tree = ast.parse(open(path, encoding="utf-8").read())
    used = {node.attr for node in ast.walk(tree)
            if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "_colors"}
    margin_tokens = {"BG", "TEXT", "TEXT_SECONDARY", "SEPARATOR", "hex_to_rgb"}
    assert used and all(name.startswith("PHOTO_") or name in margin_tokens for name in used), used
    assert not used & {"PHOTO_SELECTED", "PHOTO_SELECTED_OUTER", "PHOTO_REGION_FILL", "PHOTO_REGION_LINE"}
    assert not {name for name in used if "ACCENT" in name}
    assert qa.NOTICE_BG_COLOR == colors.hex_to_rgb(colors.BG)
    assert qa.NOTICE_TEXT_COLOR == colors.hex_to_rgb(colors.TEXT)
    assert qa.NOTICE_SECONDARY_COLOR == colors.hex_to_rgb(colors.TEXT_SECONDARY)
    assert qa.NOTICE_RULE_COLOR == colors.hex_to_rgb(colors.SEPARATOR)
    for value in (qa.TEXT_COLOR, qa.BANNER_COLOR, qa.SUSPECT_COLOR, qa.EXCLUDED_COLOR, qa.HALO_COLOR,
                  qa.LABEL_BG_COLOR, *qa.OUTLINE_COLORS.values()):
        assert len(set(value)) == 1                # 흰색 또는 검정(무채색)


def test_no_text_is_smaller_than_min_font_px(monkeypatch):
    sizes = []
    real = qa._font

    def spy(size, weight):
        sizes.append((int(size), weight))
        return real(size, weight)

    qa._text_ink.cache_clear()
    qa._text_width.cache_clear()
    monkeypatch.setattr(qa, "_font", spy)
    # 아주 작은 영상과 작은 물체: 규칙대로라면 글자가 11 px 아래로 내려갈 자리입니다.
    shape = (60, 80)
    rgb = np.full(shape + (3,), 128, dtype=np.uint8)
    labels = np.zeros(shape, dtype=np.int32)
    labels[20:24, 20:24] = 1
    labels[40:43, 50:53] = 2
    cat = (labels > 0).astype(np.int32)
    draw_qa(rgb, labels, flags={1: ["edge"], 2: [qa.SUSPECT_FLAG]},
            excluded=[{"reason": "small", "bbox": [60, 5, 3, 3]}], banner=["축척 없음", "둘째", "셋째", "넷째", "다섯째"],
            category_labels=cat, category_names=["배경", "낟알"])
    draw_qa(rgb, labels, flags={1: ["edge"], 2: [qa.SUSPECT_FLAG]},
            excluded=[{"reason": "small", "bbox": [60, 5, 3, 3]}], banner=["축척 없음", "둘째", "셋째", "넷째", "다섯째"],
            category_labels=cat, category_names=["배경", "낟알"], notice_area="overlay")
    draw_qa(rgb, labels, numbers=False, flags={1: ["edge"]})
    qa._text_ink.cache_clear()
    qa._text_width.cache_clear()
    assert sizes, "글자를 그리지 않았습니다"
    assert min(s for s, _ in sizes) >= qa.MIN_FONT_PX == 11
    assert {w for _, w in sizes} <= {400, 600}
    assert qa.qa_style((10, 10))["font_px"] >= 11 and qa.qa_style((10, 10))["tag_font_px"] >= 11


def test_font_below_minimum_is_refused():
    with pytest.raises(ValueError) as err:
        qa._font(qa.MIN_FONT_PX - 1, 400)
    assert "11 px" in str(err.value)


def test_fonts_are_bundled_and_use_basic_layout():
    assert set(qa.FONT_FILES) == {400, 600}
    font_dir = os.path.join(os.path.dirname(os.path.abspath(qa.__file__)), "fonts")
    for weight, name in qa.FONT_FILES.items():
        assert name.startswith("Pretendard-")
        assert os.path.isfile(os.path.join(font_dir, name))
        assert qa._font(20, weight).layout_engine == ImageFont.Layout.BASIC
    # 두 굵기는 실제로 다른 글꼴입니다.
    assert qa._text_ink("주의", 20, 600)[0].sum() > qa._text_ink("주의", 20, 400)[0].sum()


def test_pill_on_white_photo_has_contrast_5_7():
    shape = (300, 400)
    rgb = np.full(shape + (3,), 255, dtype=np.uint8)
    labels = np.zeros(shape, dtype=np.int32)
    labels[disk(shape, 200, 150, 50)] = 1
    out = draw_qa(rgb, labels)
    font_px = qa.qa_style(shape, 100.0)["font_px"]
    anchor = qa._object_shapes(labels)[0][2]
    x, y, w, h = qa._pill_box(shape, "1", (anchor[0] + 0.5, anchor[1] + 0.5), font_px)
    pill = out[y:y + h, x:x + w, 0]
    assert np.all(out[y + h // 2, x - 3:x] == 255)          # 알약 바로 밖은 흰 사진 그대로(그림자 없음)
    values = set(np.unique(pill).tolist())
    assert 102 in values and 255 in values
    assert pill.min() == 102                        # 알약 안에서 가장 어두운 값 = 255 × 0.4
    lum = lambda v: ((v / 255.0 + 0.055) / 1.055) ** 2.4
    ratio = (lum(255) + 0.05) / (lum(102) + 0.05)
    assert ratio >= 5.7, ratio
    assert math.isclose(qa.LABEL_BG_ALPHA, 0.60)
    assert h == max(qa._text_ink("1", font_px, 600)[0].shape[0] + 2, int(math.floor(font_px * 1.25 + 0.5)))


def test_repeated_text_is_rendered_once():
    qa._text_ink.cache_clear()
    a = qa._text_ink("12!", 24, 600)
    b = qa._text_ink("12!", 24, 600)
    assert a[0] is b[0] and not a[0].flags.writeable
    rgb, labels, flags, excluded, banner = busy_scene()
    draw_qa(rgb, labels, flags=flags, excluded=excluded, banner=banner)
    before = qa._text_ink.cache_info()
    draw_qa(rgb, labels, flags=flags, excluded=excluded, banner=banner)
    after = qa._text_ink.cache_info()
    assert after.misses == before.misses and after.hits > before.hits
