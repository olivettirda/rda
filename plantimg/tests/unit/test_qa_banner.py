"""QA 그림의 '축척 없음' 주의 줄(검증 F-03)과 QA 그림 파일 이름 겹침(검증 F-02).

SPEC 11장: 주의 표시(가장자리에 닿음, 분리된 물체, 축척 없음)는 화면과 QA 그림에 보인다.
DESIGN 2.4·6장: 주의 줄은 왼쪽 위 안내 상자(검정 60 % 둥근 사각형)에 줄마다 '주의'(SemiBold 600) + 이유(Regular
400)를 흰 글자(BANNER_COLOR)로 씁니다. 노랑·주황을 쓰지 않습니다. banner 에는 이유만 넣고 '주의' 는 draw_qa 가
붙입니다.

그리는 부분의 판정은 정의에서 옵니다. 검정 바탕(0)에서는 상자 바탕도 0 × 0.4 = 0 이고 글자 값은 Pillow 가 그린
덮임 정도 그대로이므로, 결과는 같은 글꼴·크기·자리로 따로 그린 글과 픽셀까지 같아야 합니다.
"""

import importlib.util
import io
import os

import numpy as np
import pytest

from plantimg.api import read_image, write_image
from plantimg.qa import BANNER_COLOR, draw_qa, qa_style

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SHAPE = (300, 400)


def load_tool():
    spec = importlib.util.spec_from_file_location("phase3_qa_tool_banner",
                                                  os.path.join(ROOT, "tools", "phase3_qa.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


tool = load_tool()

NO_SCALE = "축척 없음: 길이·면적이 px 단위입니다"


def scene(value=40):
    rgb = np.full(SHAPE + (3,), value, dtype=np.uint8)
    labels = np.zeros(SHAPE, dtype=np.int32)
    labels[150:250, 250:350] = 1          # 왼쪽 위에서 멀리 둔 물체 하나
    return rgb, labels


def layout(lines):
    from plantimg import qa
    return qa._banner_layout(SHAPE, lines)


def glyph_canvas(rows, font_px):
    """안내 상자의 글('주의' 600 + 이유 400)을 Pillow 로 따로 그린 (H, W) uint8(검정 바탕)."""
    from PIL import Image, ImageDraw, ImageFont
    from plantimg import qa

    def font(weight):
        path = os.path.join(ROOT, "plantimg", "fonts", qa.FONT_FILES[weight])
        return ImageFont.truetype(path, font_px, layout_engine=ImageFont.Layout.BASIC)

    canvas = Image.new("L", (SHAPE[1], SHAPE[0]), 0)
    draw = ImageDraw.Draw(canvas)
    for row in rows:
        if "label_x" in row:
            draw.text((row["label_x"], row["pen_y"]), qa.NOTICE_LABEL, font=font(600), fill=255)
        draw.text((row["text_x"], row["pen_y"]), row["text"], font=font(400), fill=255)
    return np.array(canvas)


def test_banner_is_drawn_in_top_left_notice_box_in_banner_colour():
    assert tuple(BANNER_COLOR) == (255, 255, 255)          # 흰 글자(예전 노랑이 아님)
    rgb, labels = scene()
    plain = draw_qa(rgb, labels)
    out = draw_qa(rgb, labels, banner=NO_SCALE, notice_area="overlay")
    lay = layout([NO_SCALE])
    x0, y0, x1, y1 = lay["box"]
    # 상자는 왼쪽 위 여백 자리에서 시작하고, 영상 높이의 BANNER_TARGET_HEIGHT_FRACTION 안에 듭니다.
    from plantimg import qa
    assert x0 == y0 == lay["margin"]
    assert y1 <= qa.BANNER_TARGET_HEIGHT_FRACTION * SHAPE[0]
    assert lay["font_px"] == qa_style(SHAPE, None)["font_px"]
    # 상자 밖은 그대로이고, 상자 안은 검정 60 % 바탕(40 → 16) 위에 흰 글자입니다.
    outside = np.ones(SHAPE, dtype=bool)
    outside[y0:y1, x0:x1] = False
    np.testing.assert_array_equal(out[outside], plain[outside])
    r = lay["radius"]
    assert np.all(out[y0 + r:y1 - r, x0 + 1:x0 + 4] == 16)            # 왼쪽 곧은 변 안쪽(글자 없음)
    box = out[y0:y1, x0:x1].astype(np.int16)
    assert np.all(box[..., 0] == box[..., 1]) and np.all(box[..., 1] == box[..., 2])   # 흰·검 사이 값뿐
    assert (box.min(axis=2) >= 200).sum() > 30                        # 흰 글자(11 px 글자는 가장자리가 섞임)
    assert box.max() == 255
    # 물체 둘레(윤곽·번호)는 그대로입니다: 상자가 닿지 않는 아래쪽 절반은 같아야 합니다.
    np.testing.assert_array_equal(out[150:], plain[150:])


def test_notice_label_is_semibold_and_reason_is_regular():
    """줄마다 '주의'(SemiBold 600) + 이유(Regular 400). 검정 바탕에서 따로 그린 글과 픽셀까지 같습니다."""
    from plantimg import qa
    shape_rgb = np.zeros(SHAPE + (3,), dtype=np.uint8)
    lines = [NO_SCALE, "분리 의심 1개(?)"]
    out = draw_qa(shape_rgb, np.zeros(SHAPE, dtype=np.int32), banner=lines, notice_area="overlay")
    lay = layout(lines)
    assert [r["kind"] for r in lay["rows"]] == ["label", "label"]
    assert [r["text"] for r in lay["rows"]] == lines
    expected = glyph_canvas(lay["rows"], lay["font_px"])
    np.testing.assert_array_equal(out[..., 0], expected)
    np.testing.assert_array_equal(out[..., 1], expected)
    np.testing.assert_array_equal(out[..., 2], expected)
    # 같은 자리에 '주의' 를 Regular 로 그리면 달라야 합니다(굵기를 실제로 가려내는 시험인지 확인).
    from PIL import Image, ImageDraw, ImageFont
    regular = ImageFont.truetype(os.path.join(ROOT, "plantimg", "fonts", qa.FONT_FILES[400]), lay["font_px"],
                                 layout_engine=ImageFont.Layout.BASIC)
    alt = Image.fromarray(expected.copy())
    row = lay["rows"][0]
    x_end = row["text_x"] - 1
    ImageDraw.Draw(alt).rectangle((row["label_x"] - 2, row["top"], x_end, row["top"] + lay["pitch"] - 1), fill=0)
    ImageDraw.Draw(alt).text((row["label_x"], row["pen_y"]), qa.NOTICE_LABEL, font=regular, fill=255)
    assert (np.array(alt) != expected).any()


def test_two_banner_lines_are_stacked():
    rgb, labels = scene()
    one = draw_qa(rgb, labels, banner=["축척 없음"], notice_area="overlay")
    two = draw_qa(rgb, labels, banner=["축척 없음", "둘째 줄"], notice_area="overlay")
    white_one = np.nonzero(one[:140].min(axis=2) >= 200)[0]        # 물체 윤곽(149 행부터)은 빼고 봅니다
    white_two = np.nonzero(two[:140].min(axis=2) >= 200)[0]
    assert white_two.max() > white_one.max()
    lay = layout(["축척 없음", "둘째 줄"])
    a, b = lay["rows"]
    assert a["label_x"] == b["label_x"] and a["text_x"] == b["text_x"]   # 라벨과 이유가 두 줄에서 같은 열
    assert b["top"] - a["top"] == lay["pitch"]


@pytest.mark.parametrize("banner", [None, [], "", ["  "], ["주의:"], "주의 : "])
def test_empty_banner_leaves_picture_unchanged(banner):
    rgb, labels = scene()
    np.testing.assert_array_equal(draw_qa(rgb, labels, banner=banner), draw_qa(rgb, labels))


@pytest.mark.parametrize("banner", ["축척 없음", ["OK", "–"], "NO SCALE - values in px", NO_SCALE])
def test_korean_and_ascii_banner_is_accepted(banner):
    rgb, labels = scene()
    out = draw_qa(rgb, labels, banner=banner, notice_area="overlay")
    assert (out[:140].min(axis=2) >= 200).any()


@pytest.mark.parametrize("prefix", ["주의: ", "주의:", "  주의 ：", "주의 : "])
def test_notice_label_in_banner_text_is_not_doubled(prefix):
    rgb, labels = scene()
    np.testing.assert_array_equal(draw_qa(rgb, labels, banner=prefix + "축척 없음"),
                                  draw_qa(rgb, labels, banner="축척 없음"))


@pytest.mark.parametrize("banner", [[1], ["OK", None], "축척\n없음", "축척\t없음", "a\x00b", "a\rb", "a b",
                                    "a\x85b"])
def test_control_character_or_non_text_banner_is_refused(banner):
    rgb, labels = scene()
    with pytest.raises(ValueError) as err:
        draw_qa(rgb, labels, banner=banner)
    assert "주의 줄" in str(err.value)


def test_banner_does_not_change_inputs():
    rgb, labels = scene()
    rgb0, labels0 = rgb.copy(), labels.copy()
    lines = ["축척 없음", "둘째 줄"]
    draw_qa(rgb, labels, banner=lines)
    np.testing.assert_array_equal(rgb, rgb0)
    np.testing.assert_array_equal(labels, labels0)
    assert lines == ["축척 없음", "둘째 줄"]


def test_glyph_missing_from_font_is_drawn_as_question_mark():
    """Pretendard 에 없는 글자(한자 '胚')는 빈 네모(.notdef) 대신 '?' 로 그립니다(검증 V-02).

    '胚' 는 cp949 로 쓸 수 있어 pipeline 은 범주 이름을 그대로 둡니다. 판정: '胚' 를 넣은 그림과 그 자리에 '?' 를
    넣은 그림이 픽셀까지 같습니다(주의 줄과 범주 이름 줄 모두). 글꼴에 있는 글자('배', '…', '·')는 바꾸지 않습니다.
    """
    from plantimg import qa
    assert "胚乳".encode("cp949")
    assert not qa._has_glyph("胚", 400) and not qa._has_glyph("胚", 600)
    assert all(qa._has_glyph(ch, 400) for ch in "배…· ?!")
    assert qa._drawable("배 '胚乳'", 400) == "배 '??'" and qa.MISSING_GLYPH == "?"
    rgb = np.zeros(SHAPE + (3,), dtype=np.uint8)
    labels = np.zeros(SHAPE, dtype=np.int32)
    cat = np.zeros(SHAPE, dtype=np.int32)
    cat[200:220, 100:300] = 1
    cat[230:250, 100:300] = 2
    c1, c2 = (200, 180, 120), (230, 220, 160)
    hanja = draw_qa(rgb, labels, banner=["흐린 테두리가 '胚' 범주로 잡힐 수 있습니다"], category_labels=cat,
                    category_names=["배경", "胚乳", "胚"], category_colors={"胚乳": c1, "胚": c2})
    asked = draw_qa(rgb, labels, banner=["흐린 테두리가 '?' 범주로 잡힐 수 있습니다"], category_labels=cat,
                    category_names=["배경", "??", "?"], category_colors={"??": c1, "?": c2})
    np.testing.assert_array_equal(hanja, asked)
    lay = qa._notice_layout(SHAPE, ["흐린 테두리가 '胚' 범주로 잡힐 수 있습니다"], [("胚乳", c1), ("胚", c2)])
    assert [r["text"] for r in lay["rows"]] == ["흐린 테두리가 '?' 범주로 잡힐 수 있습니다", "??", "?"]


def test_qa_file_names_keep_plain_names_and_separate_same_stems():
    paths = ["/x/낟알.png", "/x/낟알.tif", "/x/잎.png", "/x/A.png", "/x/a.bmp"]
    names = tool.qa_file_names(paths)
    assert names == ["낟알_png_QA.jpg", "낟알_tif_QA.jpg", "잎_QA.jpg", "A_png_QA.jpg", "a_bmp_QA.jpg"]
    assert len({n.casefold() for n in names}) == len(names)
    # 확장자 대소문자만 다른 경우(리눅스에서만 함께 있을 수 있음)도 겹치지 않게 번호를 붙입니다.
    names2 = tool.qa_file_names(["/x/b.png", "/x/b.PNG"])
    assert names2 == ["b_png_QA.jpg", "b_png_2_QA.jpg"]


def grain_image(n):
    """검정 바탕에 떨어진 낟알 n 개(서로 다른 개수로 두 사진을 구별합니다)."""
    rgb = np.full((160, 160 * n + 40, 3), 10, dtype=np.uint8)
    yy, xx = np.mgrid[0:rgb.shape[0], 0:rgb.shape[1]]
    for i in range(n):
        m = ((xx + 0.5 - (80 + 160 * i)) / 50.0) ** 2 + ((yy + 0.5 - 80) / 25.0) ** 2 <= 1.0
        rgb[m] = (196, 160, 104)
    return rgb


def test_same_stem_different_extension_is_not_overwritten(tmp_path):
    src = tmp_path / "입력"
    out = tmp_path / "결과"
    src.mkdir()
    write_image(str(src / "낟알.png"), grain_image(1))
    write_image(str(src / "낟알.tif"), grain_image(2))
    stream = io.StringIO()
    rows, failures = tool.run(str(src), str(out), recipe="종자", split=False, stream=stream)
    assert failures == []
    assert [r["물체 수"] for r in rows] == [1, 2]
    qa_files = sorted(p.name for p in out.iterdir() if p.suffix == ".jpg")
    assert qa_files == ["낟알_png_QA.jpg", "낟알_tif_QA.jpg"]
    # 두 사진 모두 dpi 가 없어 '축척 없음' 주의 줄이 사진 아래 흰 여백에 붙습니다(높이는 qa.notice_height).
    # 너비가 달라 여백 높이도 다를 수 있으므로 사진마다 셉니다. 사진 부분 크기(160 × 너비)로 두 그림을 가립니다.
    from plantimg import qa
    m1, m2 = qa.notice_height((160, 200), [NO_SCALE]), qa.notice_height((160, 360), [NO_SCALE])
    assert m1 > 0 and m2 > 0
    assert read_image(str(out / "낟알_png_QA.jpg")).shape == (160 + m1, 200, 3)
    assert read_image(str(out / "낟알_tif_QA.jpg")).shape == (160 + m2, 360, 3)
    text = stream.getvalue()
    assert "낟알.png → 낟알_png_QA.jpg" in text and "낟알.tif → 낟알_tif_QA.jpg" in text


def test_tool_writes_no_scale_banner_only_when_scale_is_missing(tmp_path, monkeypatch):
    """도구(tools/phase3_qa.py)는 축척이 없을 때 pipeline 의 '축척 없음' 이유 한 줄을 그대로 draw_qa 에 넘기고,
    draw_qa 는 그것을 사진 아래 흰 여백(notice_area='below')에만 씁니다. 사진 부분은 주의 없이 그린 그림과 픽셀까지
    같습니다(예전 왼쪽 위 상자처럼 물체를 가리지 않음). dpi 가 있는 사진에는 주의 줄도 여백도 없습니다."""
    from plantimg import pipeline, qa
    assert tool.NO_SCALE_BANNER is pipeline.NO_SCALE_BANNER == NO_SCALE    # 두 곳에 다른 글이 생기지 않게
    seen = []
    real = tool.draw_qa

    def spy(*args, **kwargs):
        out = real(*args, **kwargs)
        plain = real(*args, **dict(kwargs, banner=None, info=None))
        seen.append((kwargs.get("banner"), kwargs.get("notice_area"), out, plain))
        return out

    monkeypatch.setattr(tool, "draw_qa", spy)
    src = tmp_path / "입력"
    src.mkdir()
    write_image(str(src / "dpi 없음.png"), grain_image(1))
    tool.run(str(src), str(tmp_path / "결과"), recipe="종자", split=False, stream=io.StringIO())
    assert [(b, a) for b, a, _, _ in seen] == [([NO_SCALE], "below")]
    _, _, out, plain = seen[0]
    h, w = plain.shape[:2]
    assert (h, w) == (160, 200)
    margin = qa.notice_height((h, w), [NO_SCALE])
    assert margin > 0 and out.shape == (h + margin, w, 3)
    np.testing.assert_array_equal(out[:h], plain)                       # 사진 부분은 그대로(상자 없음)
    below = out[h:]
    assert (below.max(axis=2) < 128).sum() > 30                         # 여백에 '주의' + 이유(짙은 글자)
    assert (below.reshape(-1, 3) == qa.NOTICE_BG_COLOR).all(axis=1).mean() > 0.7
    # 예전 'overlay' 로 그렸다면 상자가 사진을 덮었을 자리도 그대로입니다.
    x0, y0, x1, y1 = qa._banner_layout((h, w), [NO_SCALE])["box"]
    np.testing.assert_array_equal(out[y0:y1, x0:x1], plain[y0:y1, x0:x1])

    # dpi 가 있는 사진은 주의 줄 없음(여백도 없음)
    seen.clear()
    src2 = tmp_path / "입력2"
    src2.mkdir()
    write_image(str(src2 / "600dpi.png"), grain_image(1))
    tool._add_png_dpi(str(src2 / "600dpi.png"), 600)
    tool.run(str(src2), str(tmp_path / "결과2"), recipe="종자", split=False, stream=io.StringIO())
    assert [(b, a) for b, a, _, _ in seen] == [(None, "below")]
    _, _, out, plain = seen[0]
    assert out.shape == plain.shape == (160, 200, 3)
    np.testing.assert_array_equal(out, plain)
