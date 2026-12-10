"""write_image 의 dpi(TIFF 해상도)와 SmartGrain 대조용 도형 TIFF 도구(tools/sg_shapes_tiff.py, 추가 명세 9장 1).

도형은 합성입니다. 도구가 쓴 TIFF 를 다시 읽어 픽셀과 dpi 가 맞는지, CSV 의 값이 measure_objects_sg 와 같은지,
도형이 추가 명세 8장 시험(tests/unit/test_sg_shape.py)의 식·인자와 같은지 봅니다.
"""

import csv
import importlib.util
import inspect
import math
import os

import numpy as np
import pytest
from PIL import Image

from plantimg import api, io
from plantimg.api import measure_objects_sg, read_image, remove_thin_parts, write_image
from plantimg.io import ImageWriteError
from plantimg.scale import read_dpi

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


TOOL = _load(os.path.join(ROOT, "tools", "sg_shapes_tiff.py"), "sg_shapes_tiff_tool")
SHAPE_TESTS = _load(os.path.join(HERE, "test_sg_shape.py"), "sg_shape_tests_for_tiff")


def small_rgb():
    rgb = np.zeros((50, 60, 3), np.uint8)
    rgb[10:20, 10:30] = (200, 150, 100)
    rgb[30:45, 5:55, 1] = 77
    return rgb


# ---------------------------------------------------------------------------
# write_image 의 dpi
# ---------------------------------------------------------------------------

def test_write_image_의_서명은_path_rgb_가_앞이고_dpi_는_선택():
    assert api.write_image is io.write_image
    params = inspect.signature(api.write_image).parameters
    assert list(params)[:2] == ["path", "rgb"]
    assert params["dpi"].default is None and params["dpi"].kind is inspect.Parameter.KEYWORD_ONLY
    assert params["jpeg_quality"].kind is inspect.Parameter.KEYWORD_ONLY


@pytest.mark.parametrize("ext", [".tif", ".tiff", ".TIF"])
@pytest.mark.parametrize("dpi", [600, 1200, 300, np.int64(600)])
def test_TIFF_에_dpi_를_적고_다시_읽으면_같다(tmp_path, ext, dpi):
    path = str(tmp_path / ("한글 폴더 (1)") / ("현미 600dpi" + ext))
    rgb = small_rgb()
    write_image(path, rgb, dpi=dpi)
    assert np.array_equal(read_image(path), rgb)
    assert read_dpi(path) == (float(dpi), float(dpi))
    with Image.open(path) as im:
        assert tuple(float(v) for v in im.info["dpi"]) == (float(dpi), float(dpi))


def test_dpi_를_주지_않으면_예전과_같은_파일(tmp_path):
    rgb = small_rgb()
    a, b = str(tmp_path / "a.tif"), str(tmp_path / "b.tif")
    write_image(a, rgb)
    write_image(b, rgb, dpi=None)
    with open(a, "rb") as fa, open(b, "rb") as fb:
        assert fa.read() == fb.read()
    assert read_dpi(a) is None


@pytest.mark.parametrize("dpi", [True, False, 0, -600, 600.0, "600", 10 ** 7, 1.5])
def test_잘못된_dpi_는_거절하고_파일을_쓰지_않는다(tmp_path, dpi):
    path = str(tmp_path / "x.tif")
    with pytest.raises(ImageWriteError, match="dpi"):
        write_image(path, small_rgb(), dpi=dpi)
    assert not os.path.exists(path)


@pytest.mark.parametrize("ext", [".png", ".jpg", ".jpeg", ".bmp"])
def test_TIFF_가_아니면_dpi_를_받지_않는다(tmp_path, ext):
    path = str(tmp_path / ("x" + ext))
    with pytest.raises(ImageWriteError, match="TIFF"):
        write_image(path, small_rgb(), dpi=600)
    assert not os.path.exists(path)
    write_image(path, small_rgb())                  # dpi 없이는 예전처럼 씁니다
    assert os.path.exists(path)


# ---------------------------------------------------------------------------
# 대조용 도형 도구
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def made(tmp_path_factory):
    out = str(tmp_path_factory.mktemp("도형") / "sg_대조용_도형")
    rows, checks = TOOL.make_shapes(out)
    return out, rows, checks


def read_csv(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.reader(f))


def test_도형은_8장_시험의_식과_인자_그대로():
    T = SHAPE_TESTS
    want = {
        "타원_0도": T.ellipse(260, 260, 130.3, 129.6, 80, 40, 0),
        "타원_30도": T.ellipse(260, 260, 130.3, 129.6, 80, 40, 30),
        "타원_73도": T.ellipse(260, 260, 130.3, 129.6, 80, 40, 73),
        "뾰족한_낟알_73도": T.lens(420, 420, 210.2, 209.7, 86, 39, 73),
        "비대칭_낟알_20도": T.asym_grain(420, 420, 210.2, 209.7, 86, 44, 34, 0.30, 20),
        "까락_낟알_45도": T.awned(420, 420, 210.2, 209.7, 86, 39, 45),
    }
    got = TOOL.shape_masks()
    assert tuple(got) == TOOL.SG_SHAPES
    for name, mask in want.items():
        assert np.array_equal(got[name], mask), name
    rect = got["직사각형_101x41"]
    ys, xs = np.nonzero(rect)
    assert (xs.max() - xs.min() + 1, ys.max() - ys.min() + 1) == (101, 41) and rect.sum() == 101 * 41


def test_도구가_쓴_TIFF_는_600_dpi_이고_픽셀이_같다(made):
    out, rows, checks = made
    names = sorted(f for f in os.listdir(out) if f.endswith(".tif"))
    assert names == sorted(n + ".tif" for n in TOOL.SG_SHAPES)
    masks = TOOL.shape_masks()
    for name in TOOL.SG_SHAPES:
        path = os.path.join(out, name + ".tif")
        back = read_image(path)
        assert np.array_equal(back, TOOL.to_rgb(masks[name]))
        assert read_dpi(path) == (600.0, 600.0)
        # 어두운 배경 위 밝은 물체(두 색뿐)
        colours = {tuple(int(v) for v in c) for c in np.unique(back.reshape(-1, 3), axis=0)}
        assert colours == {TOOL.BACKGROUND, TOOL.OBJECT}
    assert all(c["픽셀 같음"] and c["dpi"] == (600.0, 600.0) and c["물체 수"] == 1 and c["분석 마스크 같음"]
               for c in checks)


def test_CSV_는_utf_8_sig_이고_값은_measure_objects_sg_와_같다(made):
    out, rows, checks = made
    with open(os.path.join(out, TOOL.CSV_NAME), "rb") as f:
        assert f.read(3) == b"\xef\xbb\xbf"
    table = read_csv(os.path.join(out, TOOL.CSV_NAME))
    assert table[0] == TOOL.CSV_HEADER
    body = table[1:]
    assert len(body) == len(TOOL.SG_SHAPES) + len(TOOL.THIN_SETTINGS) == 15
    assert all(r[0] == "합성 도형" for r in body)
    col = {name: i for i, name in enumerate(TOOL.CSV_HEADER)}
    masks = TOOL.shape_masks()
    s = 25.4 / 600
    for r in body:
        n = int(r[col["까락·지경 제거 세기"]])
        kernel = r[col["요소 모양"]]
        m = masks[r[col["도형"]]]
        if n:
            m = remove_thin_parts(m, n, kernel)
        else:
            assert kernel == "-"
        (mm,) = measure_objects_sg(m, mm_per_px=s)
        (px,) = measure_objects_sg(m)
        for key, name in (("SG_L", "길이_SG_mm"), ("SG_W", "폭_SG_mm"), ("SG_LWR", "장폭비_SG"), ("SG_AS", "면적_SG_mm2"),
                          ("SG_PL", "둘레_SG_mm"), ("SG_CS", "원형도_SG"), ("SG_DS", "교점중심거리_SG_mm(대조용)")):
            assert float(r[col[name]]) == mm[key], (r[1], name)
        for key, name in (("SG_L", "길이_SG_px"), ("SG_W", "폭_SG_px"), ("SG_AS", "면적_SG_px2"), ("SG_PL", "둘레_SG_px"),
                          ("SG_DS", "교점중심거리_SG_px(대조용)")):
            assert float(r[col[name]]) == px[key], (r[1], name)
        assert int(r[col["dpi"]]) == 600
        assert (int(r[col["가로_px"]]), int(r[col["세로_px"]])) == (m.shape[1], m.shape[0])
    awned = [(int(r[col["까락·지경 제거 세기"]]), r[col["요소 모양"]]) for r in body if r[1] == "까락_낟알_45도"]
    assert awned == [(0, "-")] + TOOL.THIN_SETTINGS


def test_CSV_값은_8장_회귀값과_맞는다(made):
    """회귀값이 있는 도형(E0, E30, LENS73, ASYM20, AWN45 세기 4)은 8장 시험의 허용 오차 안에서 같습니다(px)."""
    out, rows, checks = made
    table = read_csv(os.path.join(out, TOOL.CSV_NAME))
    col = {name: i for i, name in enumerate(table[0])}
    by = {(r[1], int(r[col["까락·지경 제거 세기"]]), r[col["요소 모양"]]): r for r in table[1:]}
    pairs = {"E0": ("타원_0도", 0, "-"), "E30": ("타원_30도", 0, "-"), "LENS73": ("뾰족한_낟알_73도", 0, "-"),
             "ASYM20": ("비대칭_낟알_20도", 0, "-"), "AWN45_rect4": ("까락_낟알_45도", 4, "rect"),
             "AWN45_disk4": ("까락_낟알_45도", 4, "disk")}
    names = {"SG_AS": "면적_SG_px2", "SG_PL": "둘레_SG_px", "SG_L": "길이_SG_px", "SG_W": "폭_SG_px",
             "SG_LWR": "장폭비_SG", "SG_CS": "원형도_SG", "SG_DS": "교점중심거리_SG_px(대조용)"}
    for reg, key in pairs.items():
        r = by[key]
        for k, name in names.items():
            assert abs(float(r[col[name]]) - SHAPE_TESTS.REGRESSION[reg][k]) <= SHAPE_TESTS.TOL[k], (reg, k)
    rect = by[("직사각형_101x41", 0, "-")]
    assert float(rect[col["길이_SG_px"]]) == pytest.approx(math.hypot(100, 40), abs=1e-9)


def test_읽어보기와_main(made, tmp_path, capsys):
    out, rows, checks = made
    with open(os.path.join(out, TOOL.README_NAME), encoding="utf-8-sig") as f:
        text = f.read()
    assert "합성" in text and "samples/smartgrain_manual/" in text
    assert TOOL.main(["--out", str(tmp_path / "다른 폴더")]) == 0
    printed = capsys.readouterr().out
    assert "[합성]" in printed and printed.count("다시 읽은 픽셀 같음 True") == 7
