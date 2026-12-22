"""Phase 10 뺄 물체 후보 표시(odd_shape·short_piece) 시험의 합성 장면. 실제 사진이 아닙니다.

검은 바탕에 낟알 색 물체를 그립니다(자동 임계값 Otsu 로 갈림). 물체는 서로 떨어져 있고 사진 테두리에 닿지 않습니다.
- 낟알: 장축 반지름 40, 단축 반지름 15 px 타원(넓이 약 1885 px, 충실도 0.97 안팎, Feret 약 81 px).
- 'L' : 두께 10 px 의 'ㄴ' 자 모양(81 × 81 px 상자). 충실도가 낮아 'odd_shape'.
- 'big': 반지름 84 × 30 px 타원(넓이가 낟알의 4배 넘음, 충실도는 높음). 넓이 규칙으로 'odd_shape'.
- 'short': 반지름 20 × 12 px 타원(Feret 약 41 px, 낟알의 0.75배보다 짧음). 'short_piece'.
- 'dust': 반지름 5 px 원(넓이 약 80 px). 기준 물체(10번째로 큰 물체 넓이의 0.1배 이상)가 아니라 표시하지 않음.
모든 수(넓이·충실도·Feret)는 시험이 analyze_image 로 다시 재서 씁니다. 여기 적은 수는 그리는 크기입니다.
"""

import numpy as np

import cv2

GRAIN_RGB = (196, 160, 104)
CELL_W, CELL_H = 190, 130
MARGIN = 20


def _cell_centre(col, row):
    return MARGIN + CELL_W // 2 + col * CELL_W, MARGIN + CELL_H // 2 + row * CELL_H


def draw(kind, rgb, col, row, angle=0):
    cx, cy = _cell_centre(col, row)
    if kind == "grain":
        cv2.ellipse(rgb, (cx, cy), (40, 15), angle, 0, 360, GRAIN_RGB, -1)
    elif kind == "big":
        cv2.ellipse(rgb, (cx, cy), (84, 30), 0, 0, 360, GRAIN_RGB, -1)
    elif kind == "short":
        cv2.ellipse(rgb, (cx, cy), (20, 12), angle, 0, 360, GRAIN_RGB, -1)
    elif kind == "L":
        x0, y0 = cx - 40, cy - 40
        cv2.rectangle(rgb, (x0, y0), (x0 + 10, y0 + 80), GRAIN_RGB, -1)
        cv2.rectangle(rgb, (x0, y0 + 70), (x0 + 80, y0 + 80), GRAIN_RGB, -1)
    elif kind == "dust":
        cv2.circle(rgb, (cx, cy), 5, GRAIN_RGB, -1)
    else:
        raise ValueError(kind)


def scene(kinds, cols=5):
    """kinds(물체 종류 목록)를 왼쪽 위부터 cols 칸씩 줄지어 그린 (H, W, 3) uint8 사진."""
    rows = (len(kinds) + cols - 1) // cols
    rgb = np.zeros((2 * MARGIN + rows * CELL_H, 2 * MARGIN + cols * CELL_W, 3), dtype=np.uint8)
    for i, kind in enumerate(kinds):
        draw(kind, rgb, i % cols, i // cols, angle=(i * 25) % 180)
    return rgb


# 기본 장면: 낟알 14개 + L + big + short + dust = 18개(10개 이상이라 표시를 셈)
MAIN_KINDS = ["grain"] * 14 + ["L", "big", "short", "dust"]
# 9개(10개 미만이라 표시를 세지 않음)와 10개(셈)
NINE_KINDS = ["grain"] * 7 + ["L", "short"]
TEN_KINDS = ["grain"] * 8 + ["L", "short"]
# 대부분이 볼록하지 않은 장면(L 12개 + 낟알 3개 + short): 기준 물체의 충실도 중앙값이 0.80 미만이라 표시하지 않음
MOSTLY_ODD_KINDS = ["L"] * 12 + ["grain"] * 3 + ["short"]


# 표시가 여섯 개 넘게 붙는 장면(낟알 14 + L 7 + 짧은 조각 7 = 28개, 한 줄 5칸): 모양 다름 7개, 싸라기 의심 7개.
# 화면 알림이 번호를 다섯 개보다 많이 적는지 보는 데 씁니다(Phase 10 재수정 3차, 독립 재확인 R2-01).
SEVEN_KINDS = ["grain"] * 14 + ["L"] * 7 + ["short"] * 7


# 물체가 많은 장면(낟알 60 + 짧은 조각 5 + L 3 = 68개, 한 줄 10칸): 맞춤 배율에서 번호 알약이 숨는 크기(재수정 V2-V2-03 흐름 시험)
MANY_KINDS = ["grain"] * 60 + ["short"] * 5 + ["L"] * 3
MANY_COLS = 10


def both_scene():
    """두 표시가 다 붙는 물체가 있는 장면(Phase 10 재수정, 독립 검증 V2-V2-02): 낟알 13개 + 짧은 조각 + 작은 'ㄴ' 자(두께 5 px,
    32 × 32 px 상자, 칸 (4, 2)). 'ㄴ' 자는 충실도가 낮아 'odd_shape' 이면서 짧아 'short_piece' 도 붙습니다(번호 옆 글자는 '△')."""
    rgb = scene(["grain"] * 13 + ["short"])
    cx, cy = _cell_centre(4, 2)
    x0, y0 = cx - 16, cy - 16
    cv2.rectangle(rgb, (x0, y0), (x0 + 5, y0 + 32), GRAIN_RGB, -1)
    cv2.rectangle(rgb, (x0, y0 + 27), (x0 + 32, y0 + 32), GRAIN_RGB, -1)
    return rgb


def kinds_by_label(res, kinds):
    """analyze_image 결과의 물체 번호 → 그린 종류. 물체의 무게중심이 든 칸으로 찾습니다."""
    out = {}
    for r in res["rows"]:
        x, y = float(r["X"]), float(r["Y"])
        mm = res["conditions"]["scale"]["mm_per_px"]
        if mm:
            x, y = x / mm, y / mm
        col = int((x - MARGIN) // CELL_W)
        row = int((y - MARGIN) // CELL_H)
        out[int(r["Label"])] = kinds[row * 5 + col]
    return out
