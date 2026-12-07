"""QA 그림의 '축척 없음' 주의 줄(검증 F-03)과 QA 그림 파일 이름 겹침(검증 F-02).

SPEC 11장: 주의 표시(가장자리에 닿음, 분리된 물체, 축척 없음)는 화면과 QA 그림에 보인다.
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


def scene():
    rgb = np.full(SHAPE + (3,), 40, dtype=np.uint8)
    labels = np.zeros(SHAPE, dtype=np.int32)
    labels[150:250, 250:350] = 1          # 왼쪽 위에서 멀리 둔 물체 하나
    return rgb, labels


def yellow(img):
    return np.all(img == BANNER_COLOR, axis=2)


def test_banner_is_drawn_top_left_in_banner_colour():
    rgb, labels = scene()
    plain = draw_qa(rgb, labels)
    out = draw_qa(rgb, labels, banner="NO SCALE - values in px")
    assert not yellow(plain).any()
    ys, xs = np.nonzero(yellow(out))
    assert ys.size > 0
    style = qa_style(SHAPE, None)
    # 첫 줄은 왼쪽 위, 글자 높이의 몇 배 안에 있습니다.
    assert ys.max() < 3 * style["text_height"] + 10
    assert xs.min() < 2 * style["text_height"]
    # 물체 둘레(윤곽·번호)는 그대로입니다: 주의 줄이 닿지 않는 아래쪽 절반은 같아야 합니다.
    np.testing.assert_array_equal(out[150:], plain[150:])


def test_two_banner_lines_are_stacked():
    rgb, labels = scene()
    one = yellow(draw_qa(rgb, labels, banner=["NO SCALE"]))
    two = yellow(draw_qa(rgb, labels, banner=["NO SCALE", "SECOND LINE"]))
    assert np.nonzero(two)[0].max() > np.nonzero(one)[0].max()


@pytest.mark.parametrize("banner", [None, [], "", ["  "]])
def test_empty_banner_leaves_picture_unchanged(banner):
    rgb, labels = scene()
    np.testing.assert_array_equal(draw_qa(rgb, labels, banner=banner), draw_qa(rgb, labels))


@pytest.mark.parametrize("banner", ["축척 없음", ["OK", "–"], [1]])
def test_non_ascii_or_non_text_banner_is_refused(banner):
    rgb, labels = scene()
    with pytest.raises(ValueError):
        draw_qa(rgb, labels, banner=banner)


def test_banner_does_not_change_inputs():
    rgb, labels = scene()
    rgb0, labels0 = rgb.copy(), labels.copy()
    draw_qa(rgb, labels, banner="NO SCALE")
    np.testing.assert_array_equal(rgb, rgb0)
    np.testing.assert_array_equal(labels, labels0)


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
    assert read_image(str(out / "낟알_png_QA.jpg")).shape == (160, 200, 3)
    assert read_image(str(out / "낟알_tif_QA.jpg")).shape == (160, 360, 3)
    text = stream.getvalue()
    assert "낟알.png → 낟알_png_QA.jpg" in text and "낟알.tif → 낟알_tif_QA.jpg" in text


def test_tool_writes_no_scale_banner_only_when_scale_is_missing(tmp_path, monkeypatch):
    seen = []
    real = tool.draw_qa

    def spy(*args, **kwargs):
        seen.append(kwargs.get("banner"))
        return real(*args, **kwargs)

    monkeypatch.setattr(tool, "draw_qa", spy)
    src = tmp_path / "입력"
    src.mkdir()
    write_image(str(src / "dpi 없음.png"), grain_image(1))
    tool.run(str(src), str(tmp_path / "결과"), recipe="종자", split=False, stream=io.StringIO())
    assert seen == [[tool.NO_SCALE_BANNER]]

    # dpi 가 있는 사진은 주의 줄 없음
    seen.clear()
    src2 = tmp_path / "입력2"
    src2.mkdir()
    write_image(str(src2 / "600dpi.png"), grain_image(1))
    tool._add_png_dpi(str(src2 / "600dpi.png"), 600)
    tool.run(str(src2), str(tmp_path / "결과2"), recipe="종자", split=False, stream=io.StringIO())
    assert seen == [None]
