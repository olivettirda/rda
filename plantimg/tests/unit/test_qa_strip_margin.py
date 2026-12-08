"""QA 그림 'below' 여백: 가로로 긴 띠 사진에서는 여백이 사진 높이보다 클 수 있습니다(검증 R3C-02, 사용자 결정 '추천안(가)').

R3C-02: 가로로 긴 띠 사진(예: 높이 600 × 너비 7016)에서는 여백 글자를 '긴 변 1200 px 축소본에서 13 px'(NOTICE_PREVIEW_*)
로 정하므로 여백이 사진 높이보다 클 수 있습니다. 같은 띠를 세로로 두면 0.1배 아래입니다. 동작은 그대로 두고
plantimg.qa 모듈 설명과 도구 범례에 한 문장으로 적습니다.
아래 여백 높이는 이 판(71f02ef + 코어 V-D1-01)에서 notice_plan 을 실행해 얻은 값을 숫자로 고정한 것입니다. 배치 규칙이
바뀌면 이 숫자가 바뀌므로 알 수 있습니다. 설명 문장을 보는 시험은 고치기 전 판에서 실패합니다.
"""

import importlib.util
import os

import pytest

from plantimg import qa
from plantimg.pipeline import NO_SCALE_BANNER

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

B1 = [NO_SCALE_BANNER]
B3 = B1 + ["흐린 테두리가 '배' 범주로 잡힐 수 있습니다", "분리 조각 3개는 낟알이 아닐 수 있습니다(번호 옆 ?)"]
CATS = ["배", "배유"]

# (사진 (높이, 너비), 주의 줄, 범주 이름) → (여백 높이 px, 여백 글자 px). 실행값(2026-12-08).
PINNED = [
    ((600, 7016), B1, [], 266, 77),
    ((600, 7016), B3, [], 502, 77),
    ((600, 7016), B3, CATS, 785, 77),
    ((400, 5000), B1, [], 191, 55),
    ((400, 5000), B3, [], 361, 55),
    ((400, 5000), B3, CATS, 565, 55),
    # 같은 띠를 세로로 두면 여백은 사진 높이의 0.1배 아래입니다.
    ((7016, 600), B3, CATS, 639, 39),
    ((5000, 400), B3, CATS, 426, 26),
]


@pytest.mark.parametrize("shape, banner, cats, height, font", PINNED)
def test_띠_사진_여백_높이_고정(shape, banner, cats, height, font):
    plan = qa.notice_plan(shape, banner, cats, "below")
    assert plan["drawn"] and plan["hidden"] == 0 and plan["hidden_categories"] == 0
    assert (plan["height"], plan["font_px"]) == (height, font)
    assert qa.notice_height(shape, banner, cats) == height


def test_가로_띠는_여백이_사진_높이보다_클_수_있고_세로로_두면_작다():
    assert qa.notice_height((600, 7016), B3, CATS) > 600
    assert qa.notice_height((400, 5000), B3, CATS) > 400
    assert qa.notice_height((7016, 600), B3, CATS) < 0.1 * 7016
    assert qa.notice_height((5000, 400), B3, CATS) < 0.1 * 5000


def test_qa_모듈_설명에_한_문장():
    doc = qa.__doc__
    assert qa.STRIP_MARGIN_NOTE in doc
    note = qa.STRIP_MARGIN_NOTE
    note.encode("cp949")
    assert note.endswith("다.") and note.count(". ") == 0 and "!" not in note
    assert "가로로 긴 띠 사진" in note and "사진 높이보다" in note


def test_도구_범례에_한_문장():
    spec = importlib.util.spec_from_file_location("phase3_qa_strip", os.path.join(ROOT, "tools", "phase3_qa.py"))
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    lines = [x for x in tool.legend_lines() if "가로로 긴 띠 사진" in x]
    assert len(lines) == 1
    line = lines[0]
    line.encode("cp949")
    assert line.strip().startswith("- ") and line.rstrip().endswith("다.")
    assert line.count(". ") == 0                               # 한 문장
    assert "사진 높이보다" in line and "번호 알약" not in line
