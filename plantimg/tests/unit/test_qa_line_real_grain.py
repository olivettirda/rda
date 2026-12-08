"""실제 낟알 크기에서의 QA 그림 선 굵기와 그 설명(독립 검증 VI-04).

QA-6 결정('추천안대로')은 '긴 변 1600 px 로 볼 때 흰 선 2 px 로 정하고 사진 크기에 비례'입니다. 그런데 qa_style 은 예전
규칙대로 선 굵기를 '물체 넓이 중앙값의 원 지름 / 15' 이하로 줄입니다. 그래서 실제 낟알 크기(A4 스캔의 현미·벼)에서는
1600 px 로 줄여 볼 때 흰 선이 2 px 에 이르지 않습니다(600 dpi 현미 흰 6 px → 1.37 px).
모듈 설명은 '7016 px 9 px, 14000 px 18 px' 만 적어, 실제 낟알에서도 그 값이 나오는 것처럼 읽혔습니다.

이 시험은 두 가지를 봅니다.
    1. 실제 낟알 크기에서 qa_style 이 내는 값(실행해서 확인한 값을 고정). 지름 상한과 기준 보기 크기 중 어느 쪽을
       따를지는 사용자 결정 대기이므로(docs/DECISIONS.md VI-04) 값은 바꾸지 않았습니다.
    2. 모듈 설명과 qa_style 설명이 그 값을 적고, '9 px · 18 px' 은 지름이 135 · 270 px 이상일 때만이라고 밝히는지.
       설명의 숫자는 이 시험에서 qa_style 로 다시 셈한 값과 맞춰 봅니다.
고치기 전 판에서는 2 가 실패합니다(설명에 실제 낟알 값이 없음).
"""

import math
from pathlib import Path

import pytest

from plantimg import qa
from plantimg.qa import qa_style

ROOT = Path(__file__).resolve().parents[2]

# 낟알 크기(길이 × 폭, mm): 검증 VI-04 와 같은 값. 원 지름 = sqrt(길이 × 폭)(넓이가 같은 타원의 원 지름).
GRAINS = {"현미": (5.1, 2.9), "벼": (7.2, 3.4)}
# A4(210 × 297 mm) 스캔의 (높이, 너비) px.
A4 = {300: (2480, 3508), 600: (4961, 7016), 1200: (9921, 14032)}

# (낟알, dpi) → (선 굵기, 흰, 검, 점선). 실행해서 확인한 값입니다(2026-12-08, 3.13·3.11 같음).
REAL = {
    ("현미", 300): (3, 3, 2, 12),
    ("현미", 600): (6, 6, 3, 24),
    ("현미", 1200): (12, 12, 6, 48),
    ("벼", 300): (3, 3, 2, 12),
    ("벼", 600): (7, 7, 4, 28),
    ("벼", 1200): (15, 15, 8, 60),
}


def grain_diameter_px(grain, dpi):
    length, width = GRAINS[grain]
    return math.sqrt(length * width) / 25.4 * dpi


def preview(white, shape, side=1600):
    return white * side / float(max(shape))


def flat(text):
    return " ".join(text.split())


@pytest.mark.parametrize("grain, dpi", sorted(REAL))
def test_실제_낟알_크기의_선_굵기는_지름_상한을_따른다(grain, dpi):
    shape = A4[dpi]
    d = grain_diameter_px(grain, dpi)
    s = qa_style(shape, d)
    assert (s["line"], s["outline_white"], s["outline_black"], s["dash"]) == REAL[(grain, dpi)]
    assert s["line"] == int(d // 15)                       # 지름 / 15 상한이 정한 값
    ref = qa_style(shape, None)                            # 상한이 없을 때(기준 보기 크기만)
    assert ref["outline_white"] > s["outline_white"]
    assert abs(preview(ref["outline_white"], shape) - 2.0) <= 0.5 * 1600.0 / max(shape) + 1e-9
    # 1600 px 로 줄여 보면 2 px 에 못 미칩니다(현미 1.37 px, 벼 1.37 · 1.60 · 1.71 px).
    assert 1.3 < preview(s["outline_white"], shape) < 1.8


def test_현미는_dpi_와_상관없이_1600_미리보기_1_37px():
    got = [round(preview(qa_style(A4[dpi], grain_diameter_px("현미", dpi))["outline_white"], A4[dpi]), 2)
           for dpi in (300, 600, 1200)]
    assert got == [1.37, 1.37, 1.37]


def _real_grain_phrases():
    """설명에 있어야 할 문구. 숫자는 qa_style 로 다시 셉니다."""
    shape = A4[600]
    rice = qa_style(shape, grain_diameter_px("현미", 600))
    paddy = qa_style(shape, grain_diameter_px("벼", 600))
    need = [15 * qa_style(A4[dpi], None)["line"] for dpi in (600, 1200)]
    return [
        "실제 낟알",
        "600 dpi 현미",
        f"지름 약 {grain_diameter_px('현미', 600):.0f} px",
        f"흰 {rice['outline_white']} px",
        f"{preview(rice['outline_white'], shape):.2f} px",
        f"600 dpi 벼는 {preview(paddy['outline_white'], shape):.2f} px",
        f"지름 {need[0]}·{need[1]} px 이상일 때",
        "VI-04",
    ]


def test_모듈_설명에_실제_낟알_값과_지름_조건이_있다():
    doc = flat(qa.__doc__)
    assert "긴 변 1600 px 로 볼 때 흰 선 2 px" in doc       # 결정 문구는 그대로
    missing = [p for p in _real_grain_phrases() if p not in doc]
    assert missing == []


def test_qa_style_설명에_실제_낟알_값과_지름_조건이_있다():
    doc = flat(qa_style.__doc__)
    missing = [p for p in _real_grain_phrases() if p not in doc]
    assert missing == []
    # '7016 px 9 px' 는 지름 상한이 없을 때의 값이라고 같은 문장에서 밝힙니다.
    assert "지름 상한이 없을 때" in doc


def test_결정_기록에_VI_04_가_있다():
    text = (ROOT / "docs" / "DECISIONS.md").read_text(encoding="utf-8")
    assert "| VI-04 |" in text
