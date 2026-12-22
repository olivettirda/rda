"""tools/phase3_qa.py 가 analyze_image 의 경고('warnings')를 QA 그림·표준 출력에 옮기는지(D1, D2).

analyze_image 는 monkeypatch 로 바꿔 약속된 모양의 합성 결과를 돌려줍니다(코어의 실제 반영을 기다리지 않음).
약속(plantimg/pipeline.py, 2026-12-08): 'warnings' 는 {'code', 'level', 'message', 'advice', 'banner', 'details'}
dict 의 목록이고 순서는 WARNING_ORDER(no_scale → edge_midtone_category → split_suspect)입니다. banner 는 QA 그림의
'주의' 라벨 뒤에 쓸 한국어 이유 한 줄('주의' 는 넣지 않음)입니다.
도구는 banner 를 같은 글은 한 번만 draw_qa(banner=...) 로 넘기고, 경고가 없으면 banner=None 입니다. 'warnings' 키가
없는 예전 결과에서는 예전처럼 단위가 'px' 일 때만 NO_SCALE_BANNER(= pipeline.NO_SCALE_BANNER)를 씁니다.
주의는 화면(표준 출력)과 QA 그림에만 보이고 QA 요약 CSV 에는 쓰지 않습니다(CLAUDE.md, DESIGN 6장 '주의'·11장).
QA 그림의 주의 줄은 사진 아래 흰 여백에 씁니다(도구가 draw_qa 에 notice_area='below' 를 넘김).
'no_scale' 경고는 권고 줄 바로 다음에 이 도구에서 할 일(--dpi, tool.NO_SCALE_TOOL_HINT)을 한 줄 덧붙입니다.
아래 가짜 경고의 글은 약속(2026-12-08 코어 3차: message·advice 각 3문장 이하, 한 문장에 한 뜻)의 꼴을 따른 예입니다
(pipeline 이 실제로 만드는 글과 같은지는 pipeline 시험이 봅니다).
"""

import csv
import importlib.util
import io
import os

import numpy as np
import pytest

from plantimg import pipeline
from plantimg.api import write_image
from plantimg.qa import NOTICE_LABEL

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
    "message": ("배경과 '배유' 사이의 중간색이 '배'로 분류됩니다. 테두리가 흐리면 '배' 면적이 실제보다 커질 수 "
                "있습니다. 이 사진에서는 물체 안 '배' 픽셀 413개 가운데 95개(23.0 %)가 배경에서 2 px 안의 "
                "테두리에 있습니다."),
    "advice": "배경을 '배'·'배유' 모두와 다른 색(예: 파랑)으로 바꿔 찍으면 줄어듭니다. 값은 보정하지 않았습니다.",
    "banner": "흐린 테두리가 '배' 범주로 잡힐 수 있습니다", "details": {"category": "배"},
}
SUSPECT = {
    "code": "split_suspect", "level": "warning",
    "message": ("번호 옆 '?' 물체 1개(번호 2)는 둘레의 대부분이 분리선이나 다른 조각과 맞닿아 있습니다. 덩어리 "
                "가운데에 생긴 낟알 아닌 조각이거나 사방이 다른 낟알에 둘러싸인 낟알일 수 있습니다."),
    "advice": ("QA 그림에서 확인해 주십시오. 낟알이 아니면 화면에서 빼 주십시오. 값은 보정하지 않고 ImageJ와 같이 "
               "한 물체로 두었습니다."),
    "banner": "분리 조각 1개는 낟알이 아닐 수 있습니다(번호 옆 ?)", "details": {"labels": [2]},
}
NO_SCALE = {
    "code": "no_scale", "level": "info",
    "message": "축척이 없어 길이·면적을 px 단위로 냈습니다.",
    "advice": "mm 단위로 내려면 사진의 dpi를 입력하거나 자로 축척을 정해 주십시오.",
    "banner": pipeline.NO_SCALE_BANNER, "details": {},
}
# Phase 9(2026-12-21): pipeline.WARNING_ORDER 에 code 다섯이 더해져(실제 스캔 경고) 도구의 이름도 그 자리대로
# 늘었습니다. 예전 값은 ("축척 없음", "흐린 테두리", "분리 의심") 이었고, 예전 세 이름과 서로 간 순서는 그대로입니다.
# Phase 9b(GrainShape 대조 F5·F3): code 둘(thin_fragments, edge_removed_largest)이 더해져 그 자리대로 두 이름이
# 늘었습니다. Phase 9 의 값은 ("축척 없음", "임계값 차이", "큰 물체", "흐린 테두리", "배경 두 색", "까락 제거로 사라짐",
# "작은 물체 많음", "분리 의심") 이었고, 그 여덟 이름과 서로 간 순서는 그대로입니다.
# Phase 10(2026-12-22, 뺄 물체 후보 알림): code 둘(odd_shape_objects, short_pieces)이 맨 끝에 더해져 두 이름이
# 늘었습니다. 앞의 열 이름과 서로 간 순서는 그대로입니다(docs/DECISIONS.md 2026-12-22 Phase 10).
ALL_NAMES = ("축척 없음", "임계값 차이", "큰 물체", "흐린 테두리", "배경 두 색", "까락 제거로 사라짐",
             "까락 제거로 잘린 조각", "작은 물체 많음", "분리 의심", "가장자리로 빠진 큰 물체",
             "모양 다름", "싸라기 의심")
# fake_result 의 물체 둘이 모두 분리 조각이라 생기는 '이상해 보이는 점'. 경고가 있어도 이것만 있어야 합니다.
ODD_FROM_FAKE = "분리된 물체가 절반 이상(2/2)"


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
    areas = []
    real = tool.draw_qa

    def spy(*args, **kwargs):
        seen.append(kwargs.get("banner"))
        areas.append(kwargs.get("notice_area"))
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
    assert areas == ["below"] * len(seen)                       # 주의 줄은 언제나 사진 아래 흰 여백
    return seen, rows, stream.getvalue(), out


def test_banners_from_warnings_are_passed_once_in_order(tmp_path, monkeypatch):
    dup = dict(SUSPECT, code="split_suspect_again")             # 같은 banner 글 → 한 번만
    padded = dict(MIDTONE, code="midtone_padded", banner="  " + MIDTONE["banner"] + " ")   # 앞뒤 빈칸만 다름 → 한 번
    empty = dict(NO_SCALE, code="note_without_banner", banner="")
    warnings = [NO_SCALE, MIDTONE, SUSPECT, dup, padded, empty]
    seen, rows, text, out = run_with(tmp_path, monkeypatch, lambda rgb: fake_result(rgb, "px", warnings))
    assert seen == [[NO_SCALE["banner"], MIDTONE["banner"], SUSPECT["banner"]]]
    # 도구는 '주의' 라벨을 붙이지 않습니다(draw_qa 가 붙임).
    assert not any(b.startswith(NOTICE_LABEL) for b in seen[0])
    assert (out / "사진 1_QA.jpg").is_file()


def test_no_warnings_means_no_banner_even_in_mm(tmp_path, monkeypatch):
    seen, rows, text, _ = run_with(tmp_path, monkeypatch, lambda rgb: fake_result(rgb, "mm", []))
    assert seen == [None]
    assert rows[0]["주의"] == "" and rows[0]["이상해 보이는 점"] == ODD_FROM_FAKE
    assert "주의 - " not in text


def test_warning_banner_is_used_when_scale_exists(tmp_path, monkeypatch):
    # 축척이 있어도(단위 mm) 경고의 banner 는 씁니다(예전 도구는 축척이 없을 때만 썼음).
    seen, rows, _, _ = run_with(tmp_path, monkeypatch, lambda rgb: fake_result(rgb, "mm", [MIDTONE]))
    assert seen == [[MIDTONE["banner"]]]
    assert rows[0]["주의"] == "흐린 테두리"


def test_no_scale_banner_is_the_pipeline_constant():
    # 두 곳에 다른 글이 생기지 않게 도구는 pipeline 의 상수를 그대로 씁니다(같은 객체).
    assert tool.NO_SCALE_BANNER is pipeline.NO_SCALE_BANNER
    assert tool.NO_SCALE_BANNER == "축척 없음: 길이·면적이 px 단위입니다"


@pytest.mark.parametrize("unit, want", [("px", [[pipeline.NO_SCALE_BANNER]]), ("mm", [None])])
def test_old_result_without_warnings_key_keeps_old_behaviour(tmp_path, monkeypatch, unit, want):
    seen, rows, text, _ = run_with(tmp_path, monkeypatch,
                                   lambda rgb: fake_result(rgb, unit, with_key=False))
    assert seen == want
    assert rows[0]["주의"] == "" and rows[0]["이상해 보이는 점"] == ODD_FROM_FAKE


def test_messages_advice_and_names_are_reported_on_screen_only(tmp_path, monkeypatch):
    warnings = [NO_SCALE, MIDTONE, SUSPECT]
    seen, rows, text, out = run_with(tmp_path, monkeypatch, lambda rgb: fake_result(rgb, "px", warnings))
    # 표준 출력: 사진마다 '주의 - <짧은 이름>: <설명>' 과 권고. 'no_scale' 은 권고 다음에 도구 안내 줄(--dpi).
    assert ("    주의 - 축척 없음: " + NO_SCALE["message"] + "\n"
            "      권고: " + NO_SCALE["advice"] + "\n"
            "      " + tool.NO_SCALE_TOOL_HINT + "\n"
            "    주의 - 흐린 테두리: " + MIDTONE["message"] + "\n"
            "      권고: " + MIDTONE["advice"] + "\n"
            "    주의 - 분리 의심: " + SUSPECT["message"] + "\n"
            "      권고: " + SUSPECT["advice"] + "\n") in text
    assert text.count("권고:") == 3 and text.count(tool.NO_SCALE_TOOL_HINT) == 1
    # 화면의 표: '주의' 칸에 한국어 짧은 이름(나온 순서). code 는 쓰지 않습니다.
    assert rows[0]["주의"] == "축척 없음, 흐린 테두리, 분리 의심"
    assert "| 축척 없음, 흐린 테두리, 분리 의심 |" in text
    for w in warnings:
        assert w["code"] not in text
    # '이상해 보이는 점'(CSV 에도 쓰는 칸)과 CSV 파일에는 주의를 쓰지 않습니다(DESIGN 6·11장).
    assert rows[0]["이상해 보이는 점"] == ODD_FROM_FAKE
    raw = (out / "phase3_summary.csv").read_bytes().decode("utf-8-sig")
    with open(out / "phase3_summary.csv", encoding="utf-8-sig", newline="") as f:
        table = list(csv.DictReader(f))
    assert list(table[0].keys()) == tool.COLUMNS                 # CSV 열은 COLUMNS 뿐('주의' 칸 없음)
    assert "주의" not in tool.COLUMNS and tool.TABLE_COLUMNS == tool.COLUMNS + ["주의"]
    for w in warnings:
        for part in (w["code"], w["message"], w["banner"]):
            assert part not in raw
    for name in ALL_NAMES:
        assert name not in raw
    # 범례: '!' 와 '?' 표시의 뜻
    assert "번호 옆 '!'" in text and "번호 옆 '?'" in text and "분리 의심" in text


def test_warning_without_advice_has_no_advice_line(tmp_path, monkeypatch):
    """권고가 빈 경고는 권고 줄이 없습니다. 'no_scale' 은 권고가 비어도 도구 안내 줄을 설명 줄 바로 다음에 씁니다."""
    quiet = dict(SUSPECT, advice="")
    bare = dict(NO_SCALE, advice="  ")
    seen, rows, text, _ = run_with(tmp_path, monkeypatch, lambda rgb: fake_result(rgb, "px", [bare, quiet]))
    assert ("    주의 - 축척 없음: " + NO_SCALE["message"] + "\n"
            "      " + tool.NO_SCALE_TOOL_HINT + "\n"
            "    주의 - 분리 의심: " + SUSPECT["message"] + "\n") in text
    assert "권고:" not in text


def test_no_scale_hint_only_for_no_scale(tmp_path, monkeypatch):
    seen, rows, text, _ = run_with(tmp_path, monkeypatch, lambda rgb: fake_result(rgb, "mm", [MIDTONE, SUSPECT]))
    assert tool.NO_SCALE_TOOL_HINT not in text and "이 도구에서는 --dpi" not in text
    assert text.count("권고:") == 2


def test_console_with_warnings_is_cp949(tmp_path, monkeypatch):
    """경고 설명·권고·범례를 cp949(한국어 Windows 콘솔)로 내보내도 깨지지 않습니다."""
    monkeypatch.setattr(tool, "analyze_image", lambda rgb, **kw: fake_result(rgb, "px", [NO_SCALE, MIDTONE, SUSPECT]))
    src = tmp_path / "입력"
    src.mkdir()
    write_image(str(src / "사진 1.png"), np.full((80, 160, 3), 10, dtype=np.uint8))
    raw = io.BytesIO()
    stream = io.TextIOWrapper(raw, encoding="cp949", errors="strict", newline="\n")
    rows, failures = tool.run(str(src), str(tmp_path / "결과"), recipe="종자", split=True, stream=stream)
    stream.flush()
    assert failures == []
    text = raw.getvalue().decode("cp949")
    assert MIDTONE["message"] in text and SUSPECT["message"] in text
    assert SUSPECT["advice"] in text and tool.NO_SCALE_TOOL_HINT in text


def test_warning_names_cover_pipeline_order():
    assert tuple(tool.WARNING_NAMES) == pipeline.WARNING_ORDER
    assert tuple(tool.WARNING_NAMES[c] for c in pipeline.WARNING_ORDER) == ALL_NAMES
    res = {"warnings": [MIDTONE, dict(MIDTONE, details={"category": "투명부"}), NO_SCALE, {"code": "new_code"}]}
    assert tool.warning_names(res) == ["흐린 테두리", "축척 없음", "new_code"]    # 같은 이름은 한 번, 모르는 code 는 그대로
    assert tool.warning_name("split_suspect") == "분리 의심"


def test_banner_lines_helper_ignores_bad_entries():
    res = {"unit": "mm", "warnings": [{"code": "x"}, "문자열", {"code": "y", "banner": None},
                                      {"code": "z", "banner": "   "}, {"code": "ok", "banner": "OK"}]}
    assert tool.banner_lines(res) == ["OK"]
    assert tool.warning_codes(res) == ["x", "y", "z", "ok"]
    # 도구는 순서를 바꾸지 않습니다(순서는 pipeline 의 WARNING_ORDER 가 정함). 받은 순서 그대로 넘깁니다.
    assert tool.banner_lines({"warnings": [SUSPECT, MIDTONE]}) == [SUSPECT["banner"], MIDTONE["banner"]]
    assert tool.banner_lines({"warnings": []}) is None and tool.banner_lines({"unit": "px", "warnings": []}) is None
