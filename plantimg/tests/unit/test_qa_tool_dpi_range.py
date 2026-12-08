"""QA 도구 --dpi: 터무니없이 크거나 작은 값은 아무것도 쓰기 전에 멈춥니다(3차 검증 지적 VR3-03).

예전에는 --dpi 1e300 이면 세 장 모두 ZeroDivisionError 로 실패하며 '사진 파일이 열리는지 확인' 이라는 엉뚱한 안내를
냈고, 0.001 이나 1e-300 은 받아들여 표에 '0(사용자)' 로 적었습니다.
"""
import importlib.util
import io
import os

import numpy as np
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _load_tool():
    spec = importlib.util.spec_from_file_location("phase3_qa_dpi_range", os.path.join(ROOT, "tools", "phase3_qa.py"))
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    return tool


tool = _load_tool()


def test_range_numbers_are_fixed():
    assert tool.DPI_MIN == 1.0
    assert tool.DPI_MAX == 1000000.0


OUT_OF_RANGE = [1e300, "1e300", 1e7, "1000001", 0.999, "0.001", 1e-300, "1e-300"]


@pytest.mark.parametrize("value", OUT_OF_RANGE)
def test_out_of_range_dpi_stops_before_writing(tmp_path, value):
    src = tmp_path / "입력"
    src.mkdir()
    from plantimg.api import write_image
    write_image(str(src / "사진.png"), np.full((40, 60, 3), 20, np.uint8))
    out = tmp_path / "결과"
    stream = io.StringIO()
    with pytest.raises(SystemExit) as info:
        tool.run(str(src), str(out), stream=stream, dpi=value)
    message = str(info.value)
    message.encode("cp949")
    assert message.startswith("--dpi 값 '")
    assert "쓸 수 없습니다." in message
    assert "1~1000000 사이의 숫자로 주십시오(예: --dpi 600)." in message
    assert not out.exists() and stream.getvalue() == ""
    with pytest.raises(ValueError):
        tool.check_dpi(value)


@pytest.mark.parametrize("value", [1, "1", 1.0, 1000000, "1e6", 25.4, 600, 12800, 50800])
def test_in_range_dpi_is_accepted(value):
    assert tool.check_dpi(value) == float(value)


def test_dpi_text_never_shows_zero_for_accepted_values():
    for v in (1.0, 1.004, 25.4, 600.0, 1000000.0):
        assert tool._dpi_text(v) not in ("0", "")
