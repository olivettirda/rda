"""tools/phase3_qa.py 가 analyze_image 의 경고('warnings')를 QA 그림·표준 출력·QA 요약표에 옮기는지(D1, D2).

analyze_image 는 monkeypatch 로 바꿔 약속된 모양의 합성 결과를 돌려줍니다(코어의 실제 반영을 기다리지 않음).
약속: 'warnings' 는 {'code', 'level', 'message', 'advice', 'banner', 'details'} dict 의 목록이고, 도구는 banner 를
같은 글자는 한 번만 draw_qa(banner=...) 로 넘기며, 경고가 없으면 banner=None 입니다. 'warnings' 키가 없는
예전 결과에서는 예전처럼 단위가 'px' 일 때만 NO_SCALE_BANNER 를 씁니다.
"""

import csv
import importlib.util
import io
import os

import numpy as np
import pytest

from plantimg.api import write_image

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def load_tool():
    spec = importlib.util.spec_from_file_location("phase3_qa_tool_warnings",
                                                  os.path.join(ROOT, "tools", "phase3_qa.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


tool = load_tool()

MIDTONE = {
    "code": "edge_midtone_category", "level": "warning",
    "message": "배경과 '배유' 사이의 테두리 중간색이 '배' 로 분류된 픽셀이 있습니다.",
    "advice": "배·배유 어느 쪽과도 색이 겹치지 않는 배경(예: 파랑)으로 찍기를 권합니다.",
    "banner": "EDGE MIDTONE -> 'embryo' (see advice)", "details": {"pixels": 12},
}
SUSPECT = {
    "code": "split_suspect", "level": "warning",
    "message": "분리 의심 물체가 1개 있습니다(번호 뒤 '?').",
    "advice": "",
    "banner": "SPLIT SUSPECT: 1 object (?)", "details": {"labels": [2]},
}
NO_SCALE = {
    "code": "no_scale", "level": "info",
    "message": "축척이 없어 결과가 px 단위입니다.",
    "advice": "스캐너 dpi 또는 자로 축척을 정해 주십시오.",
    "banner": "NO SCALE - values in px", "details": {},
}


def fake_result(rgb, unit="mm", warnings=None, with_key=True):
    h, w = rgb.shape[:2]
    labels = np.zeros((h, w), dtype=np.int32)
    labels[20:60, 20:60] = 1
    labels[20:60, 100:140] = 2
    objects = [
        {"label": 1, "area_px": 1600, "flags": ["split"], "n_parts": 2, "siblings": [2],
         "outer_boundary_share": 0.8},
        {"label": 2, "area_px": 1600, "flags": ["split", "split_suspect"], "n_parts": 2, "siblings": [1],
         "outer_boundary_share": 0.0},
    ]
    res = {"labels": labels, "rows": [], "unit": unit, "objects": objects, "excluded": [], "counts": {},
           "ratios": None, "colors": None, "category_labels": None, "category_names": None, "auto_info": None,
           "conditions": {}, "timings_s": {}}
    if with_key:
        res["warnings"] = list(warnings or [])
    return res


def run_with(tmp_path, monkeypatch, make):
    seen = []
    real = tool.draw_qa

    def spy(*args, **kwargs):
        seen.append(kwargs.get("banner"))
        return real(*args, **kwargs)

    monkeypatch.setattr(tool, "draw_qa", spy)
    monkeypatch.setattr(tool, "analyze_image", lambda rgb, **kw: make(rgb))
    src = tmp_path / "입력"
    src.mkdir()
    write_image(str(src / "사진 1.png"), np.full((80, 160, 3), 10, dtype=np.uint8))
    stream = io.StringIO()
    out = tmp_path / "결과"
    rows, failures = tool.run(str(src), str(out), recipe="종자", split=True, stream=stream)
    assert failures == []
    return seen, rows, stream.getvalue(), out


def test_banners_from_warnings_are_passed_once_in_order(tmp_path, monkeypatch):
    dup = dict(SUSPECT, code="split_suspect_again")             # 같은 banner 글자 → 한 번만
    empty = dict(NO_SCALE, code="note_without_banner", banner="")
    warnings = [MIDTONE, SUSPECT, dup, empty, NO_SCALE]
    seen, rows, text, out = run_with(tmp_path, monkeypatch, lambda rgb: fake_result(rgb, "px", warnings))
    assert seen == [[MIDTONE["banner"], SUSPECT["banner"], NO_SCALE["banner"]]]
    assert (out / "사진 1_QA.jpg").is_file()


def test_no_warnings_means_no_banner_even_in_mm(tmp_path, monkeypatch):
    seen, rows, text, _ = run_with(tmp_path, monkeypatch, lambda rgb: fake_result(rgb, "mm", []))
    assert seen == [None]
    assert "경고:" not in rows[0]["이상해 보이는 점"]


def test_warning_banner_is_used_when_scale_exists(tmp_path, monkeypatch):
    # 축척이 있어도(단위 mm) 경고의 banner 는 씁니다(예전 도구는 축척이 없을 때만 썼음).
    seen, _, _, _ = run_with(tmp_path, monkeypatch, lambda rgb: fake_result(rgb, "mm", [MIDTONE]))
    assert seen == [[MIDTONE["banner"]]]


def test_no_scale_warning_banner_is_the_tool_constant():
    assert tool.NO_SCALE_BANNER == "NO SCALE - values in px" == NO_SCALE["banner"]


@pytest.mark.parametrize("unit, want", [("px", [["NO SCALE - values in px"]]), ("mm", [None])])
def test_old_result_without_warnings_key_keeps_old_behaviour(tmp_path, monkeypatch, unit, want):
    seen, rows, text, _ = run_with(tmp_path, monkeypatch,
                                   lambda rgb: fake_result(rgb, unit, with_key=False))
    assert seen == want
    assert "경고:" not in rows[0]["이상해 보이는 점"]


def test_messages_advice_and_codes_are_reported(tmp_path, monkeypatch):
    warnings = [MIDTONE, SUSPECT, NO_SCALE]
    seen, rows, text, out = run_with(tmp_path, monkeypatch, lambda rgb: fake_result(rgb, "px", warnings))
    # 표준 출력: 사진마다 경고 설명과 권고(권고가 빈 경고는 권고 줄 없음)
    for w in warnings:
        assert w["message"] in text
    assert MIDTONE["advice"] in text and NO_SCALE["advice"] in text
    assert text.count("권고:") == 2
    # '이상해 보이는 점' 칸(QA 요약표)에 code
    odd = rows[0]["이상해 보이는 점"]
    for w in warnings:
        assert w["code"] in odd
    with open(out / "phase3_summary.csv", encoding="utf-8-sig", newline="") as f:
        table = list(csv.DictReader(f))
    assert list(table[0].keys()) == tool.COLUMNS                 # 열은 예전 그대로
    assert "edge_midtone_category" in table[0]["이상해 보이는 점"]
    # 범례: '?' 표시의 뜻
    assert "'?'" in text and "분리 의심" in text


def test_banner_lines_helper_ignores_bad_entries():
    res = {"unit": "mm", "warnings": [{"code": "x"}, "문자열", {"code": "y", "banner": None},
                                      {"code": "z", "banner": "   "}, {"code": "ok", "banner": "OK"}]}
    assert tool.banner_lines(res) == ["OK"]
    assert tool.warning_codes(res) == ["x", "y", "z", "ok"]
