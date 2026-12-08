"""tools/phase3_qa.py 의 --dpi(검증 CORE-3 의 도구 쪽: '축척 없음' 권고를 이 도구에서 따를 수 있게).

약속
- --dpi 값을 주면 모든 사진에 mm_per_px = 25.4 / dpi 를 씁니다. 사진 파일에 적힌 dpi 보다 먼저입니다(스캐너가
  72·96 dpi 를 잘못 적는 경우가 있어서).
- 파일에 dpi 가 있고 --dpi 와 값이 다르면 진행 줄에 둘 다 적습니다. PNG·BMP 가 해상도를 미터당 픽셀 수(정수)로
  적어 생기는 차이(600 dpi → 599.9988)는 같은 값으로 봅니다(tool.DPI_SAME_TOLERANCE = 0.5 px/m = 0.0127 dpi).
- 0 이하·숫자 아님·무한대·NaN 은 무엇이 안 됐는지와 할 일을 적은 글로 멈추고, 결과 폴더를 만들지 않습니다.
- 어떤 dpi 를 썼는지(파일/사용자/없음)는 표의 기존 'dpi' 칸에 적습니다. 표에 열을 새로 만들지 않습니다.
- 'no_scale' 경고가 나온 사진은 권고 줄 바로 다음에 이 도구에서 할 일(tool.NO_SCALE_TOOL_HINT)을 한 줄 씁니다.
기대값은 정의에서 옵니다: 축척은 plantimg.scale.mm_per_px_from_dpi(25.4 / dpi), 파일 dpi 는 read_dpi 가 읽은 값.
"""

import csv
import importlib.util
import io
import math
import os
import struct
import subprocess
import sys

import numpy as np
import pytest

from plantimg import pipeline
from plantimg.api import write_image
from plantimg.scale import mm_per_px_from_dpi, read_dpi

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TOOL_PATH = os.path.join(ROOT, "tools", "phase3_qa.py")


def load_tool():
    spec = importlib.util.spec_from_file_location("phase3_qa_tool_dpi", TOOL_PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


tool = load_tool()

# f339e01 의 QA 요약표 열. --dpi 를 더해도 열은 늘지 않습니다(어떤 dpi 를 썼는지는 기존 'dpi' 칸에 적음).
COLUMNS_F339E01 = [
    "파일", "합성 여부", "레시피", "크기(px)", "dpi", "물체 수", "분리로 생긴 물체 수",
    "뺀 물체 수(테두리·작음)", "걸린 시간(초)", "분석만(초)", "이상해 보이는 점",
]
NO_SCALE_ADVICE = "mm 단위로 내려면 사진의 dpi를 입력하거나 자로 축척을 정해 주십시오."


def grains_image():
    """검정 바탕에 떨어진 낟알 셋과 맞닿은 쌍 하나, 테두리에 닿은 낟알 하나(정답: 물체 5, 분리 2, 테두리 1)."""
    h, w = 240, 420
    rgb = np.full((h, w, 3), 10, dtype=np.uint8)
    yy, xx = np.mgrid[0:h, 0:w]

    def ell(cx, cy, a, b, vertical=False):
        x = xx + 0.5 - cx
        y = yy + 0.5 - cy
        if vertical:
            x, y = y, x
        return (x / a) ** 2 + (y / b) ** 2 <= 1.0

    m = ell(60, 60, 40, 20) | ell(180, 60, 40, 20) | ell(60, 170, 40, 20)
    m |= ell(250, 150, 40, 20, True) | ell(250 + 37, 150, 40, 20, True)
    m |= ell(400, 60, 40, 20)
    rgb[m] = (196, 160, 104)
    return rgb


def write_png(path, ppm=None):
    """낟알 사진을 PNG 로 쓰고, ppm(미터당 픽셀 수 (가로, 세로))을 주면 pHYs 청크를 넣습니다(스캐너 파일처럼)."""
    write_image(str(path), grains_image())
    if ppm is None:
        return
    with open(path, "rb") as f:
        data = f.read()
    end = 8 + 8 + 13 + 4
    chunk = tool._png_chunk(b"pHYs", struct.pack(">IIB", int(ppm[0]), int(ppm[1]), 1))
    with open(path, "wb") as f:
        f.write(data[:end] + chunk + data[end:])


def ppm_of(dpi):
    return int(round(dpi / 0.0254))


def make_folder(tmp_path):
    """72 dpi 로 적힌 사진, 600 dpi 로 적힌 사진(읽으면 599.9988), dpi 가 없는 사진."""
    src = tmp_path / "입력"
    src.mkdir()
    write_png(src / "스캔 72.png", (ppm_of(72), ppm_of(72)))
    write_png(src / "스캔 600.png", (ppm_of(600), ppm_of(600)))
    write_png(src / "dpi 없음.png")
    return src


def spy_scale(monkeypatch):
    """analyze_image 에 넘어간 mm_per_px 를 사진 순서대로 모읍니다(값은 진짜 analyze_image 가 냅니다)."""
    seen = []
    real = tool.analyze_image

    def spy(rgb, **kw):
        seen.append(kw.get("mm_per_px"))
        return real(rgb, **kw)

    monkeypatch.setattr(tool, "analyze_image", spy)
    return seen


def read_csv(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def progress_line(text, name):
    lines = [ln for ln in text.splitlines() if ln.startswith("  %s → " % name)]
    assert len(lines) == 1, (name, lines)
    return lines[0]


def test_user_dpi_is_used_for_every_photo_and_overrides_file_dpi(tmp_path, monkeypatch):
    src = make_folder(tmp_path)
    file72 = read_dpi(str(src / "스캔 72.png"))
    file600 = read_dpi(str(src / "스캔 600.png"))
    assert file72[0] != 72 and abs(file72[0] - 72) < 0.02           # PNG 는 px/m 정수: 72.009
    assert file600[0] != 600 and abs(file600[0] - 600) < 0.002      # 599.9988
    seen = spy_scale(monkeypatch)
    stream = io.StringIO()
    out = tmp_path / "결과"
    rows, failures = tool.run(str(src), str(out), recipe="종자", split=True, stream=stream, dpi="600")
    text = stream.getvalue()
    assert failures == []
    # 모든 사진에 25.4 / 600(파일 값 72.009·599.9988 이 아니라 사용자 값)
    want = mm_per_px_from_dpi(600)
    assert want == 25.4 / 600
    assert seen == [want, want, want]
    by_name = {r["파일"]: r for r in rows}
    # 기록: 기존 'dpi' 칸에 쓴 값과 출처. 파일 값과 다르면 파일 값도 적습니다.
    assert by_name["스캔 72.png"]["dpi"] == "600(사용자, 파일 %s)" % tool._dpi_text(file72)
    assert by_name["스캔 72.png"]["dpi"] == "600(사용자, 파일 72.01)"
    assert by_name["스캔 600.png"]["dpi"] == "600(사용자)"            # 599.9988 은 같은 값으로 봄
    assert by_name["dpi 없음.png"]["dpi"] == "600(사용자)"
    # 축척이 있으므로 '축척 없음' 주의와 도구 안내 줄이 없습니다. 물체 수는 축척과 상관없이 같습니다.
    for r in rows:
        assert r["주의"] == "" and (r["물체 수"], r["분리로 생긴 물체 수"]) == (5, 2)
    assert "축척 없음" not in text and tool.NO_SCALE_TOOL_HINT not in text
    # 진행 줄: 파일 값과 다를 때만 둘 다 적습니다.
    line72 = progress_line(text, "스캔 72.png")
    assert line72.endswith("초, --dpi 600 사용, 파일에 적힌 dpi 72.01)"), line72
    assert "파일에 적힌" not in progress_line(text, "스캔 600.png")
    assert "파일에 적힌" not in progress_line(text, "dpi 없음.png")
    assert "--dpi" not in progress_line(text, "dpi 없음.png")
    # 머리 줄: 모든 사진에 이 값을 쓴다는 것
    assert "축척: --dpi로 준 600 dpi를 모든 사진에 씁니다(%.6g mm/px)." % want in text
    # CSV: 열은 f339e01 그대로(새 열 없음), 'dpi' 칸은 표와 같은 글
    assert tool.COLUMNS == COLUMNS_F339E01
    table = read_csv(out / "phase3_summary.csv")
    assert list(table[0].keys()) == COLUMNS_F339E01
    assert {t["파일"]: t["dpi"] for t in table} == {r["파일"]: r["dpi"] for r in rows}


@pytest.mark.parametrize("value", [600, 600.0, "600", " 600 ", "6e2"])
def test_dpi_value_forms(tmp_path, monkeypatch, value):
    """숫자로 줘도 글로 줘도(명령줄) 같은 축척입니다."""
    src = tmp_path / "입력"
    src.mkdir()
    write_png(src / "dpi 없음.png")
    seen = spy_scale(monkeypatch)
    rows, failures = tool.run(str(src), str(tmp_path / "결과"), stream=io.StringIO(), dpi=value)
    assert failures == [] and seen == [25.4 / 600]
    assert rows[0]["dpi"] == "600(사용자)"
    assert tool.check_dpi(value) == 600.0


def test_file_dpi_is_used_when_option_is_not_given(tmp_path, monkeypatch):
    src = make_folder(tmp_path)
    seen = spy_scale(monkeypatch)
    stream = io.StringIO()
    rows, failures = tool.run(str(src), str(tmp_path / "결과"), recipe="종자", split=True, stream=stream)
    text = stream.getvalue()
    assert failures == []
    paths = tool.list_images(str(src))
    assert [os.path.basename(p) for p in paths] == ["dpi 없음.png", "스캔 600.png", "스캔 72.png"]
    # 파일에 적힌 값을 반올림하지 않고 그대로(SC-01), 없으면 None(px 단위)
    assert seen == [None, mm_per_px_from_dpi(read_dpi(paths[1])), mm_per_px_from_dpi(read_dpi(paths[2]))]
    assert seen[1] != 25.4 / 600
    by_name = {r["파일"]: r for r in rows}
    assert by_name["스캔 72.png"]["dpi"] == "72.01(파일)"
    assert by_name["스캔 600.png"]["dpi"] == "600(파일)"
    assert by_name["dpi 없음.png"]["dpi"] == "없음(px 단위)"
    assert by_name["dpi 없음.png"]["주의"] == "축척 없음" and by_name["스캔 72.png"]["주의"] == ""
    assert "--dpi" not in progress_line(text, "스캔 72.png")
    assert "축척: 사진 파일에 적힌 dpi를 씁니다. dpi가 없는 사진은 px 단위로 냅니다." in text


def test_process_one_records_which_dpi_was_used(tmp_path):
    src = make_folder(tmp_path)
    out = tmp_path / "결과"
    out.mkdir()
    p72 = str(src / "스캔 72.png")
    p_none = str(src / "dpi 없음.png")
    file72 = read_dpi(p72)
    _, e = tool.process_one(p72, str(out), "종자", {"split": True}, dpi=600)
    assert (e["dpi_source"], e["dpi_used"], e["file_dpi"]) == ("사용자", 600.0, file72)
    assert e["mm_per_px"] == 25.4 / 600 and e["dpi_differs"] is True and e["unit"] == "mm"
    _, e = tool.process_one(p72, str(out), "종자", {"split": True})
    assert (e["dpi_source"], e["dpi_used"], e["file_dpi"]) == ("파일", file72[0], file72)
    assert e["mm_per_px"] == mm_per_px_from_dpi(file72) and e["dpi_differs"] is False
    _, e = tool.process_one(p_none, str(out), "종자", {"split": True})
    assert (e["dpi_source"], e["dpi_used"], e["file_dpi"], e["mm_per_px"]) == ("없음", None, None, None)
    assert e["unit"] == "px" and e["dpi_differs"] is False
    _, e = tool.process_one(p_none, str(out), "종자", {"split": True}, dpi=1200)
    assert (e["dpi_source"], e["dpi_used"], e["mm_per_px"]) == ("사용자", 1200.0, 25.4 / 1200)
    assert e["dpi_differs"] is False                                   # 파일에 dpi 가 없으면 '다름' 이 아님
    with pytest.raises(ValueError):
        tool.process_one(p_none, str(out), "종자", {"split": True}, dpi=0)


def test_values_with_user_dpi_equal_analyze_image_with_that_scale(tmp_path, monkeypatch):
    """--dpi 는 축척만 정합니다. 결과는 같은 축척으로 analyze_image 를 부른 것과 비트까지 같습니다."""
    src = tmp_path / "입력"
    src.mkdir()
    write_png(src / "스캔 72.png", (ppm_of(72), ppm_of(72)))
    out = tmp_path / "결과"
    out.mkdir()
    seen = []
    real = tool.analyze_image

    def keep(rgb, **kw):
        res = real(rgb, **kw)
        seen.append(res)
        return res

    monkeypatch.setattr(tool, "analyze_image", keep)
    tool.process_one(str(src / "스캔 72.png"), str(out), "종자", {"split": True}, dpi=600)
    want = pipeline.analyze_image(grains_image(), auto=True, mm_per_px=25.4 / 600, recipe="종자",
                                  settings={"split": True})
    got = seen[0]
    np.testing.assert_array_equal(got["labels"], want["labels"])
    assert got["rows"] == want["rows"] and got["objects"] == want["objects"]
    assert got["excluded"] == want["excluded"] and got["counts"] == want["counts"]
    assert got["unit"] == "mm" and got["conditions"]["scale"]["mm_per_px"] == 25.4 / 600


def test_non_square_file_dpi(tmp_path, monkeypatch):
    """파일의 가로·세로 dpi 가 다르면 파일 값은 축척에 쓰지 않습니다(예전과 같음). --dpi 를 주면 그 값을 씁니다."""
    src = tmp_path / "입력"
    src.mkdir()
    write_png(src / "가로세로 다름.png", (ppm_of(300), ppm_of(600)))
    file_dpi = read_dpi(str(src / "가로세로 다름.png"))
    shown = tool._dpi_text(file_dpi)
    assert shown == "300×600"
    seen = spy_scale(monkeypatch)
    stream = io.StringIO()
    rows, failures = tool.run(str(src), str(tmp_path / "결과"), stream=stream)
    assert failures == [] and seen == [None]
    assert rows[0]["dpi"] == "300×600(파일, 축척에 쓰지 않음)"
    assert rows[0]["주의"] == "축척 없음" and "축척을 쓰지 않음(" in rows[0]["이상해 보이는 점"]
    assert tool.NO_SCALE_TOOL_HINT in stream.getvalue()
    seen.clear()
    stream = io.StringIO()
    rows, failures = tool.run(str(src), str(tmp_path / "결과2"), stream=stream, dpi=600)
    assert failures == [] and seen == [25.4 / 600]
    assert rows[0]["dpi"] == "600(사용자, 파일 300×600)"
    assert rows[0]["주의"] == "" and rows[0]["이상해 보이는 점"] == ""
    assert progress_line(stream.getvalue(), "가로세로 다름.png").endswith(
        "--dpi 600 사용, 파일에 적힌 dpi 300×600)")


def test_dpi_same_tolerance_is_half_a_pixel_per_metre():
    assert tool.DPI_SAME_TOLERANCE == pytest.approx(0.5 * 0.0254, rel=1e-12)
    # 600 dpi 를 px/m 정수로 적은 값(599.9988)은 600 과 같고, 72 dpi 의 2835 px/m(72.009)도 72 와 같습니다.
    for dpi in (72, 96, 300, 600, 1200, 2400):
        stored = ppm_of(dpi) * 0.0254
        assert not tool.dpi_differs((stored, stored), dpi)
    assert tool.dpi_differs((72.009, 72.009), 600)
    assert tool.dpi_differs((300.0, 600.0), 600)                         # 한 축이라도 다르면 다름
    assert not tool.dpi_differs(None, 600)
    assert tool.dpi_differs((600.0, 600.0), 600.02)


BAD_VALUES = [0, "0", -300, "-300", -0.0, "abc", "600dpi", "600 dpi", "", "  ", "nan", "inf", "-inf",
              float("nan"), float("inf"), True, "1e999", [600], "6\U0001f33e"]


@pytest.mark.parametrize("value", BAD_VALUES)
def test_bad_dpi_stops_with_what_to_do_and_writes_nothing(tmp_path, value):
    src = tmp_path / "입력"
    src.mkdir()
    write_png(src / "dpi 없음.png")
    out = tmp_path / "결과"
    stream = io.StringIO()
    with pytest.raises(SystemExit) as info:
        tool.run(str(src), str(out), stream=stream, dpi=value)
    message = str(info.value)
    message.encode("cp949")                                             # 한국어 Windows 콘솔에서도 멈추지 않음
    assert message.startswith("--dpi 값 '")
    assert "쓸 수 없습니다." in message and "0보다 큰 숫자로 주십시오(예: --dpi 600)." in message
    assert "!" not in message and "\U0001f33e" not in message
    assert not out.exists() and stream.getvalue() == ""
    with pytest.raises(ValueError) as err:
        tool.check_dpi(value)
    assert "0보다 큰 숫자로 주십시오" in str(err.value)


def test_check_dpi_accepts_positive_numbers():
    assert tool.check_dpi(None) is None
    assert tool.check_dpi(600) == 600.0 and isinstance(tool.check_dpi(600), float)
    assert tool.check_dpi("1200") == 1200.0 and tool.check_dpi(" 299.5 ") == 299.5
    assert tool.check_dpi(np.float64(96)) == 96.0 and tool.check_dpi(np.int64(300)) == 300.0


def test_no_scale_hint_follows_the_advice_line():
    """'no_scale' 경고는 권고 줄 바로 다음에 도구 안내 줄. 다른 경고에는 붙이지 않습니다."""
    hint = tool.NO_SCALE_TOOL_HINT
    assert "--dpi 600" in hint and "mm 단위" in hint and hint.endswith("냅니다.")
    hint.encode("cp949")
    assert "!" not in hint
    real = pipeline.analyze_image(np.zeros((40, 40, 3), dtype=np.uint8), auto=True, recipe="종자")
    assert [w["code"] for w in real["warnings"]] == ["no_scale"]
    assert real["warnings"][0]["advice"] == NO_SCALE_ADVICE
    lines = tool.warning_text_lines(real)
    assert lines == ["    주의 - 축척 없음: 축척이 없어 길이·면적을 px 단위로 냈습니다.",
                     "      권고: " + NO_SCALE_ADVICE,
                     "      " + hint]
    # 권고가 빈 no_scale 이면 설명 줄 바로 다음
    res = {"warnings": [dict(real["warnings"][0], advice="")]}
    assert tool.warning_text_lines(res) == [lines[0], "      " + hint]
    # 다른 경고에는 붙이지 않습니다.
    other = {"code": "split_suspect", "message": "설명입니다.", "advice": "확인해 주십시오."}
    assert tool.warning_text_lines({"warnings": [other]}) == ["    주의 - 분리 의심: 설명입니다.",
                                                              "      권고: 확인해 주십시오."]


def test_no_scale_hint_in_run_output(tmp_path):
    src = make_folder(tmp_path)
    stream = io.StringIO()
    tool.run(str(src), str(tmp_path / "결과"), stream=stream)
    text = stream.getvalue()
    block = ("    주의 - 축척 없음: 축척이 없어 길이·면적을 px 단위로 냈습니다.\n"
             "      권고: " + NO_SCALE_ADVICE + "\n"
             "      " + tool.NO_SCALE_TOOL_HINT + "\n")
    assert text.count(block) == 1                                       # dpi 없는 사진 한 장만
    assert text.count(tool.NO_SCALE_TOOL_HINT) == 1


def run_cli(args, tmp_path):
    env = dict(os.environ, PYTHONIOENCODING="cp949:strict")
    env.pop("PYTHONUTF8", None)
    return subprocess.run([sys.executable, TOOL_PATH] + list(args), env=env, capture_output=True, timeout=300,
                          cwd=str(tmp_path))


@pytest.mark.parametrize("value", ["0", "-300", "abc"])
def test_cli_bad_dpi(tmp_path, value):
    src = tmp_path / "입력"
    src.mkdir()
    write_png(src / "dpi 없음.png")
    out = tmp_path / "결과"
    proc = run_cli([str(src), "--out", str(out), "--dpi", value], tmp_path)
    assert proc.returncode == 1, proc.stderr.decode("cp949", "replace")
    err = proc.stderr.decode("cp949")
    assert "--dpi 값 '%s'" % value in err and "0보다 큰 숫자로 주십시오(예: --dpi 600)." in err
    assert "Traceback" not in err
    assert proc.stdout == b"" and not out.exists()


def test_cli_dpi_overrides_file_and_help_explains_it(tmp_path):
    src = tmp_path / "입력"
    src.mkdir()
    write_png(src / "스캔 72.png", (ppm_of(72), ppm_of(72)))
    out = tmp_path / "결과"
    proc = run_cli([str(src), "--out", str(out), "--dpi", "600"], tmp_path)
    assert proc.returncode == 0, proc.stderr.decode("cp949", "replace")
    text = proc.stdout.decode("cp949")
    assert progress_line(text, "스캔 72.png").endswith("--dpi 600 사용, 파일에 적힌 dpi 72.01)")
    assert read_csv(out / "phase3_summary.csv")[0]["dpi"] == "600(사용자, 파일 72.01)"
    # --help(한국어 Windows 콘솔 cp949 로도 나옴)
    proc = run_cli(["--help"], tmp_path)
    assert proc.returncode == 0, proc.stderr.decode("cp949", "replace")
    help_text = " ".join(proc.stdout.decode("cp949").split())
    assert "--dpi DPI" in help_text
    for words in ("25.4/dpi", "파일에 적힌 dpi보다 먼저", "72·96", "진행 줄에 둘 다", "px 단위"):
        assert words in help_text, words
    assert math.isfinite(tool.check_dpi("600"))
