"""명령줄 일괄 처리의 용지 축척(Phase 9 갈래 S 설계 6): 기본(사진마다 A4 가정 → 파일 dpi → 없음), --paper <가로>x<세로>,
--paper off, --dpi 와 함께 주면 오류(종료 코드 3), --rerun 이 같은 용지 축척을 되살림.

사진은 tools/phase7_scenes 의 합성 낟알 사진입니다(실제 사진이 아닙니다). A4 비 사진은 (세로, 가로) = (594, 420) px 이고
210/420 = 0.5 mm/px 입니다(이 시험 안에서 계산). 사진에 적힌 dpi 는 phase7_scenes 의 기본 600 dpi(PNG 23622 px/m)입니다.
"""

import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import batch_scenes as S  # noqa: E402
from plantimg import batch as B  # noqa: E402

A4_SOURCE = "A4 용지 가정(210 × 297 mm)"
A4_HW = (594, 420)
MM_600 = 1000.0 / round(600 / 0.0254)


@pytest.fixture(scope="module")
def a4(tmp_path_factory):
    return S.make_folder(tmp_path_factory.mktemp("A4 낟알"), n=2, size=A4_HW, extras=False)


@pytest.fixture(scope="module")
def camera(tmp_path_factory):
    return S.make_folder(tmp_path_factory.mktemp("4대3 낟알"), n=2, extras=False)        # 240 × 320(4:3)


def run(tmp_path, folder, extra=(), code=0, name="out"):
    out = os.path.join(str(tmp_path), name)
    rc, text = S.run_cli([folder, "--recipe", "seed_shape", "--out", out] + list(extra))
    assert rc == code, text
    return (S.only_folder(out) if code == 0 else None), text


def scales(result):
    return {im["name"]: im["scale"] for im in S.read_json(result)["images"]}


def test_기본은_A4_비_사진에_A4_용지_가정(tmp_path, a4, camera):
    res, text = run(tmp_path, a4["folder"])
    for name, sc in scales(res).items():
        assert sc["method"] == "paper" and sc["from"] == "auto" and sc["source"] == A4_SOURCE, name
        assert sc["mm_per_px"] == pytest.approx(0.5) and sc["size_px"] == [420, 594]
        assert [w["code"] for w in sc["warnings"]] == ["paper_dpi"]          # 600 dpi 와 다름
        assert "주의 · %s · 용지 가정 축척은 0.5000 mm/px이고 파일의 dpi(" % name in text
    # 4:3 사진은 예전처럼 파일 dpi
    res2, text2 = run(tmp_path, camera["folder"], name="out2")
    for sc in scales(res2).values():
        assert sc["method"] == "dpi" and sc["from"] == "file" and sc["mm_per_px"] == pytest.approx(MM_600)
    assert "주의 ·" not in text2


def test_paper_를_주면_모든_사진에_적용하고_비가_다르면_주의(tmp_path, camera):
    res, text = run(tmp_path, camera["folder"], ["--paper", "182x257"])
    record = S.read_json(res)
    assert record["batch"]["paper"] == [182.0, 257.0]
    for name, sc in scales(res).items():
        assert sc["method"] == "paper" and sc["paper_mm"] == [182.0, 257.0] and sc["size_px"] == [320, 240]
        assert sc["source"] == "용지 가정(182 × 257 mm) · %s" % B.PAPER_SOURCE_SUFFIX
        assert sc["mm_per_px"] == pytest.approx(182.0 / 240)
        assert [w["code"] for w in sc["warnings"]] == ["paper_dpi", "paper_ratio"]
        assert "주의 · %s · 사진의 긴 변/짧은 변 비(1.333)가 용지(182 × 257 mm)의 비(1.412)와 1 %% 넘게 다릅니다." % name \
            in text


def test_paper_곱하기_기호와_소수(tmp_path, a4):
    res, text = run(tmp_path, a4["folder"], ["--paper", "297×210"])
    for sc in scales(res).values():
        assert sc["source"] == "A4 용지 가정(297 × 210 mm) · " + B.PAPER_SOURCE_SUFFIX
        assert sc["mm_per_px"] == pytest.approx(0.5)
        assert [w["code"] for w in sc["warnings"]] == ["paper_dpi"]


def test_paper_off_는_자동_A4_를_끔(tmp_path, a4):
    res, text = run(tmp_path, a4["folder"], ["--paper", "off"])
    for sc in scales(res).values():
        assert sc["method"] == "dpi" and sc["from"] == "file" and sc["mm_per_px"] == pytest.approx(MM_600)
        assert "warnings" not in sc
    assert S.read_json(res)["batch"]["paper"] == "off"
    assert "주의 ·" not in text


def test_dpi_는_자동_A4_보다_앞섬(tmp_path, a4):
    res, _ = run(tmp_path, a4["folder"], ["--dpi", "300"])
    for sc in scales(res).values():
        assert sc["method"] == "dpi" and sc["source"] == "명령줄 --dpi" and sc["mm_per_px"] == pytest.approx(25.4 / 300)


def test_dpi_와_paper_를_함께_주면_종료_코드_3(tmp_path, a4):
    _, text = run(tmp_path, a4["folder"], ["--dpi", "300", "--paper", "210x297"], code=3)
    assert B.TEXT["dpi_and_paper"] in text
    _, text = run(tmp_path, a4["folder"], ["--paper", "off", "--dpi", "300"], code=3)
    assert B.TEXT["dpi_and_paper"] in text
    assert not os.path.exists(os.path.join(str(tmp_path), "out"))


@pytest.mark.parametrize("value", ["A4", "210", "210x", "x297", "210x297x1", "5x297", "210x2001", "nanx297",
                                   "infx297", "-210x297", ""])
def test_paper_값이_틀리면_종료_코드_3(tmp_path, a4, value):
    _, text = run(tmp_path, a4["folder"], ["--paper=" + value], code=3)
    assert "--paper 는 '<가로>x<세로>'(mm, 예: 210x297, 한 변 10~2000) 또는 off 여야 합니다. 받은 값: %s" % value in text


def test_rerun_은_paper_와_함께_쓰지_않음(tmp_path, a4):
    rc, text = S.run_cli(["--rerun", os.path.join(str(tmp_path), "없음", "분석조건.json"), "--paper", "210x297"])
    assert rc == 3 and B.TEXT["rerun_paper"] in text


@pytest.mark.parametrize("extra", [[], ["--paper", "182x257"]])
def test_rerun_은_같은_용지_축척을_되살림(tmp_path, a4, extra):
    first, _ = run(tmp_path, a4["folder"], extra, name="A")
    out = os.path.join(str(tmp_path), "B")
    rc, text = S.run_cli(["--rerun", os.path.join(first, "분석조건.json"), "--out", out])
    assert rc == 0, text
    second = S.only_folder(out)
    S.compare_results(first, second)
    sa, sb = scales(first), scales(second)
    assert sa == sb
    assert all(sc["method"] == "paper" for sc in sb.values())


def test_V1_01_EXIF_dpi_만_있는_A4_비_사진은_콘솔에_알림(tmp_path):
    """재수정 V1-01: 파일 dpi 없이 EXIF 에만 300 dpi 가 적힌 A4 비 JPEG 은 자동 A4(0.5 mm/px)이고, EXIF dpi 의 mm/px 와
    1 % 넘게 다르므로 콘솔에 '알림' 줄을 적습니다. 분석 조건의 '축척 주의'(scale.warnings)에는 넣지 않습니다."""
    from test_app_review_fixes import jpeg_with_exif_dpi
    folder = os.path.join(str(tmp_path), "EXIF 사진")
    os.makedirs(folder)
    tool = S._tool("phase7_scenes")
    name = "A4 EXIF 300.jpg"
    jpeg_with_exif_dpi(os.path.join(folder, name), tool.grain_photo(1, size=A4_HW), 300)
    res, text = run(tmp_path, folder)
    sc = scales(res)[name]
    assert (sc["method"], sc["from"], sc["source"]) == ("paper", "auto", A4_SOURCE)
    assert sc["file"]["exif_dpi"] == [300.0, 300.0] and sc["warnings"] == []
    assert ("알림 · %s · 용지 가정 축척은 0.5000 mm/px이고 EXIF에 적힌 dpi(300)로는 0.08467 mm/px입니다." % name) in text
    assert "주의 · %s" % name not in text
