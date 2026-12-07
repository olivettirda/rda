"""tools/phase3_qa.py: 사진마다 QA 그림과 표를 만드는 도구.

작은 합성 폴더(한글 이름)로 끝까지 돌려 봅니다. 기대 개수는 장면을 만들 때 아는 정답입니다.
"""

import csv
import importlib.util
import io
import os

import numpy as np
import pytest

from plantimg.api import read_image, write_image

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def load_tool():
    spec = importlib.util.spec_from_file_location("phase3_qa_tool", os.path.join(ROOT, "tools", "phase3_qa.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


tool = load_tool()


def grains_image():
    """검정 바탕에 떨어진 낟알 셋과 맞닿은 쌍 하나, 테두리에 닿은 낟알 하나(정답: 물체 5, 분리 2, 가장자리 1)."""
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
    m |= ell(400, 60, 40, 20)                    # 오른쪽 변에 닿음
    rgb[m] = (196, 160, 104)
    return rgb


def test_odd_points_rules():
    assert tool.odd_points(0, 0, 0, 100) == ["물체 0개"]
    assert any("30 %" in s for s in tool.odd_points(1, 0, 31, 100))
    assert tool.odd_points(1, 0, 30, 100) == []                 # 정확히 30 % 는 넘지 않음
    assert any("절반 이상" in s for s in tool.odd_points(4, 2, 1, 100))
    assert tool.odd_points(5, 2, 1, 100) == []
    truth = {"n_objects": 3, "n_split_objects": 0, "object_area_px": 100}
    odd = tool.odd_points(4, 0, 10, 1000, object_area_sum=100, truth=truth)
    assert odd == ["합성 정답 3개와 다름(+1)"]
    odd = tool.odd_points(3, 0, 10, 1000, object_area_sum=94, truth=truth)
    assert len(odd) == 1 and "-6.0 %" in odd[0]
    assert tool.odd_points(3, 0, 10, 1000, object_area_sum=95, truth=truth) == []   # 5 % 이내


def test_run_on_folder(tmp_path):
    src = tmp_path / "입력 사진"
    out = tmp_path / "결과" / "phase3_QA"
    src.mkdir()
    write_image(str(src / "낟알 1.png"), grains_image())
    (src / "깨진 파일.png").write_bytes(b"\x89PNG\r\n\x1a\nnot really")
    (src / "메모.txt").write_text("영상 아님", encoding="utf-8")
    before = sorted((p.name, p.stat().st_size) for p in src.iterdir())

    stream = io.StringIO()
    rows, failures = tool.run(str(src), str(out), recipe="종자", split=True, stream=stream)
    text = stream.getvalue()

    # 입력 폴더는 그대로
    assert sorted((p.name, p.stat().st_size) for p in src.iterdir()) == before
    # 깨진 파일은 실패 목록으로, 나머지는 계속
    assert [name for name, _ in failures] == ["깨진 파일.png"]
    assert "실패한 사진 1장" in text
    assert len(rows) == 1
    row = rows[0]
    assert row["파일"] == "낟알 1.png" and row["합성 여부"] == "아니오"
    assert row["크기(px)"] == "420×240" and row["dpi"] == "없음(px 단위)"
    assert row["물체 수"] == 5 and row["분리로 생긴 물체 수"] == 2
    assert row["뺀 물체 수(가장자리·작은 것)"] == "1(가장자리 1, 작음 0)"
    # QA 그림과 표
    qa = read_image(str(out / "낟알 1_QA.jpg"))
    assert qa.shape == (240, 420, 3)
    raw = (out / "phase3_summary.csv").read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf")
    with open(out / "phase3_summary.csv", encoding="utf-8-sig", newline="") as f:
        table = list(csv.DictReader(f))
    assert list(table[0].keys()) == tool.COLUMNS
    assert table[0]["물체 수"] == "5"
    assert "| 낟알 1.png |" in text


def test_refuses_output_inside_input(tmp_path):
    src = tmp_path / "in"
    src.mkdir()
    with pytest.raises(SystemExit):
        tool.run(str(src), str(src / "QA"), stream=io.StringIO())
