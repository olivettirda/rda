"""Phase 4 화면 흐름 시험과 캡처에 쓰는 합성 사진을 만듭니다(docs/PHASE4_PLAN.md 13장, 결정 P4-1).

실제 사진이 아닙니다. 이 사진으로 만든 캡처와 보고서에는 '합성'이라고 적습니다.

쓰는 법(저장소 뿌리에서)
    python tools/phase4_scenes.py <바탕 폴더>
<바탕 폴더> 아래에 한글·공백·괄호가 든 폴더 넷을 만들고, 만든 경로를 JSON 한 줄로 출력합니다.
    시범 사진 (합성)/현미 600dpi.png      합성 현미 스캔(tools/phase3_qa.py 의 make_seed_scan, 1600×1100, 600 dpi)
    축척 없는 사진 (합성)/현미 축척없음.png  같은 픽셀, 해상도 정보 없음(축척 없음 · px 단위 장면)
    분리 의심 (합성)/세 원 600dpi.png      서로 맞닿은 원 셋(붙은 물체 분리를 켜면 가운데 조각에 '?' 가 붙는 장면)
    잡티만 (합성)/잡티 셋 600dpi.png       최소 면적보다 작은 조각 셋뿐인 사진(물체 0개, 지운 조각 3개 장면. 검증 D-10)
<바탕 폴더>가 이미 있으면 위 네 폴더만 새로 만듭니다(다른 것은 건드리지 않습니다).

SG 화면 흐름(SG 화면 단계 C, tools/phase4_sg_e2e.js)의 장면은 따로 만듭니다.
    python tools/phase4_scenes.py --sg <바탕 폴더>
<바탕 폴더> 아래에 폴더 둘을 만들고 경로를 JSON 한 줄로 출력합니다(make_sg_scenes).
    SG 정조 (합성)/정조 600dpi.png           까락(폭 3 px)·지경 토막이 달린 합성 정조 장면 + 1 px 굵기 선 + 축에 맞춘
                                            뾰족한 낟알 하나(1800×1200, 600 dpi. make_sg_paddy)
    SG 정조 축척없음 (합성)/정조 축척없음.png   같은 픽셀, 해상도 정보 없음
"""

import importlib.util
import json
import math
import os
import shutil
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from plantimg.api import write_image  # noqa: E402

__all__ = ["make_scenes", "make_three_discs", "make_specks", "SEED_FOLDER", "SEED_NAME", "NO_SCALE_FOLDER",
           "NO_SCALE_NAME", "SUSPECT_FOLDER", "SUSPECT_NAME", "SPECKS_FOLDER", "SPECKS_NAME", "SPECK_COUNT", "DPI",
           "make_sg_paddy", "make_sg_scenes", "SG_STRAIGHT_GRAIN", "SG_FOLDER", "SG_NAME", "SG_NO_SCALE_FOLDER", "SG_NO_SCALE_NAME"]

DPI = 600
SEED_FOLDER = "시범 사진 (합성)"
SEED_NAME = "현미 600dpi.png"
NO_SCALE_FOLDER = "축척 없는 사진 (합성)"
NO_SCALE_NAME = "현미 축척없음.png"
SUSPECT_FOLDER = "분리 의심 (합성)"
SUSPECT_NAME = "세 원 600dpi.png"
SPECKS_FOLDER = "잡티만 (합성)"
SPECKS_NAME = "잡티 셋 600dpi.png"
SPECK_COUNT = 3
# SG 화면 흐름의 장면(SG 화면 단계 C)
SG_FOLDER = "SG 정조 (합성)"
SG_NAME = "정조 600dpi.png"
SG_NO_SCALE_FOLDER = "SG 정조 축척없음 (합성)"
SG_NO_SCALE_NAME = "정조 축척없음.png"


def _phase3_tool():
    """tools/phase3_qa.py 를 모듈로 불러옵니다(합성 현미 장면과 PNG 해상도 끼워 넣기를 다시 씁니다)."""
    spec = importlib.util.spec_from_file_location("plantimg_phase3_qa", os.path.join(ROOT, "tools", "phase3_qa.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def make_three_discs(radius=120, overlap=8, seed=20261209):
    """검정 배경에 서로 붙은 원 셋(600 dpi 로 볼 때 지름 약 10 mm)과 떨어진 원 하나. 돌려주는 값: (H, W, 3) uint8.

    이웃한 두 원은 overlap 픽셀 겹치고, 세 원 사이의 틈도 물체로 칠합니다(틈 없이 뭉친 세 알).
    붙은 물체 분리를 켜면 가운데 조각이 따로 나뉘어 '분리 의심'이 됩니다(사용자 결정 D2.
    tests/unit/test_pipeline_split_suspect.py 의 disc_scene(…, fill=True) 와 같은 배치).
    분리를 끄면 물체 2개, 켜면 5개(조각 3 + 가운데 조각 1 + 떨어진 원 1)입니다.
    """
    rng = np.random.default_rng(seed)
    d = 2 * radius - overlap
    pad = radius + 60
    centres = [(pad, pad), (pad + d, pad), (pad + d / 2.0, pad + d * math.sqrt(3) / 2.0)]
    lone = (pad + d + 3 * radius, pad + d / 2.0)
    width = int(lone[0] + pad)
    height = int(pad + d * math.sqrt(3) / 2.0 + pad)
    yy, xx = np.mgrid[0:height, 0:width]
    px, py = xx + 0.5, yy + 0.5
    solid = np.zeros((height, width), dtype=bool)
    for cx, cy in centres + [lone]:
        solid |= (px - cx) ** 2 + (py - cy) ** 2 <= radius ** 2
    # 세 원의 중심을 이은 삼각형 안을 칠하면 세 원 사이의 틈이 메워집니다(삼각형 가운데 원 밖인 곳이 바로 그 틈).
    inside = np.ones((height, width), dtype=bool)
    for i in range(3):
        (ax, ay), (bx, by) = centres[i], centres[(i + 1) % 3]
        inside &= (bx - ax) * (py - ay) - (by - ay) * (px - ax) >= 0
    solid |= inside
    img = np.empty((height, width, 3), dtype=np.uint8)
    img[...] = (10, 10, 12)
    img[solid] = (196, 160, 104)
    noise = rng.integers(-3, 4, size=img.shape, dtype=np.int16)
    return np.clip(img.astype(np.int16) + noise, 0, 255).astype(np.uint8)


def make_specks(count=SPECK_COUNT, size=5, shape=(400, 600)):
    """검정 배경에 작은 밝은 조각(가로·세로 size 픽셀) count 개만 있는 사진. 낟알은 없습니다. 돌려주는 값: (H, W, 3) uint8.

    600 dpi 에서 5 × 5 = 25 px 는 종자 레시피의 기본 최소 면적(0.0896 mm² = 50 px)보다 작습니다. 그래서 분석하면
    조각은 모두 지워져 물체는 0개이고, 지운 조각 수(counts.specks_removed)는 count 입니다(검증 D-10 의 장면).
    조각은 사진 테두리에서 떨어져 있고 서로도 떨어져 있습니다.
    """
    height, width = shape
    img = np.empty((height, width, 3), dtype=np.uint8)
    img[...] = (10, 10, 12)
    for i in range(count):
        x = int(round(width * (i + 1) / (count + 1.0)))
        y = height // 2 + (i % 2) * 40 - 20
        img[y:y + size, x:x + size] = (196, 160, 104)
    return img


def _unit_scene_module(name):
    """tests/unit 의 장면 도움 모듈(thin_scenes.py, export_sg_scenes.py)을 불러옵니다(tools/sg_synthetic_check.py 와 같은 길)."""
    spec = importlib.util.spec_from_file_location("phase4_scenes_" + name, os.path.join(ROOT, "tests", "unit", name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# SG 장면에 더하는 축에 맞춘 뾰족한 낟알(까락 없음): 가운데 (450, 1050)(픽셀 중심 좌표), 반 길이 70, 반 폭 30, 0도.
# 끝이 한 픽셀이고 위아래가 대칭이라 SG 길이 선이 가로, 폭 선이 세로입니다(화면의 선 픽셀을 재는 데 씁니다).
SG_STRAIGHT_GRAIN = (450.0, 1050.0, 70, 30, 0.0)


def make_sg_paddy():
    """SG 화면 흐름의 합성 사진. 돌려주는 값: (1200, 1800, 3) uint8.

    합성 정조 장면(tests/unit/thin_scenes.paddy_scene, seed 1209)에 1 px 굵기 가로 선(121 px. tests/unit/
    export_sg_scenes.paddy_with_line 과 같은 마스크)과 축에 맞춘 뾰족한 낟알 하나(SG_STRAIGHT_GRAIN, 비어 있던 칸)를 더해
    thin_scenes.to_rgb 로 칠합니다(검정 배경 위 낟알 색).
    까락(폭 3 px)이 달린 낟알이 있어 까락·지경 제거 세기를 올리면 SG 길이가 줄고, 선은 SG 로 잴 수 없어(다각형 넓이 0)
    SG 값이 비는 물체가 됩니다. 더한 낟알은 길이 선이 가로, 폭 선이 세로입니다(SG_draw 의 L 이 (380, 1050)–(520, 1050),
    W 가 (450, 1020)–(450, 1080)). 종자 레시피 기본값(Otsu, 분리 끔)으로 물체 21개, 프로그램이 뺀 물체 1개입니다
    (2026-12-10 에 plantimg.api.analyze_image 로 잰 값)."""
    scenes = _unit_scene_module("export_sg_scenes")
    mask = scenes.paddy_with_line()
    cx, cy, a, b, ang = SG_STRAIGHT_GRAIN
    assert not mask[int(cy - b - 40):int(cy + b + 41), int(cx - a - 40):int(cx + a + 41)].any()
    mask |= scenes.T.lens(mask.shape, cx, cy, a, b, ang)
    return scenes.T.to_rgb(mask)


def make_sg_scenes(base):
    """base 아래에 SG 화면 흐름의 합성 사진 둘을 만들고 경로를 돌려줍니다.

    돌려주는 값: {'base', 'sg_folder', 'sg', 'sg_noscale_folder', 'sg_noscale', 'dpi', 'note'}. 폴더 둘은 지우고 새로
    만듭니다. 'sg' 는 600 dpi(축척 있음), 'sg_noscale' 은 같은 픽셀에 해상도 정보가 없는 사본입니다.
    """
    tool = _phase3_tool()
    base = os.path.abspath(base)
    out = {"base": base, "dpi": DPI, "note": "합성 사진입니다(실제 사진이 아닙니다)."}
    rgb = make_sg_paddy()
    for key, folder_name, file_name, dpi in (("sg", SG_FOLDER, SG_NAME, DPI),
                                             ("sg_noscale", SG_NO_SCALE_FOLDER, SG_NO_SCALE_NAME, None)):
        folder = os.path.join(base, folder_name)
        shutil.rmtree(folder, ignore_errors=True)
        os.makedirs(folder)
        path = os.path.join(folder, file_name)
        write_image(path, rgb)
        if dpi is not None:
            tool._add_png_dpi(path, dpi)
        out[key + "_folder"] = folder
        out[key] = path
    return out


def make_scenes(base):
    """base 아래에 합성 사진 넷을 만들고 경로를 돌려줍니다.

    돌려주는 값: {'base', 'seed_folder', 'seed', 'noscale_folder', 'noscale', 'suspect_folder', 'suspect',
    'specks_folder', 'specks', 'dpi', 'note'}. 폴더 넷은 지우고 새로 만듭니다.
    """
    tool = _phase3_tool()
    base = os.path.abspath(base)
    out = {"base": base, "dpi": DPI, "note": "합성 사진입니다(실제 사진이 아닙니다)."}
    rgb, _truth = tool.make_seed_scan()
    plan = (
        ("seed", SEED_FOLDER, SEED_NAME, rgb, DPI),
        ("noscale", NO_SCALE_FOLDER, NO_SCALE_NAME, rgb, None),
        ("suspect", SUSPECT_FOLDER, SUSPECT_NAME, make_three_discs(), DPI),
        ("specks", SPECKS_FOLDER, SPECKS_NAME, make_specks(), DPI),
    )
    for key, folder_name, file_name, pixels, dpi in plan:
        folder = os.path.join(base, folder_name)
        shutil.rmtree(folder, ignore_errors=True)
        os.makedirs(folder)
        path = os.path.join(folder, file_name)
        write_image(path, pixels)
        if dpi is not None:
            tool._add_png_dpi(path, dpi)
        out[key + "_folder"] = folder
        out[key] = path
    return out


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) == 2 and args[0] == "--sg":
        sys.stdout.write(json.dumps(make_sg_scenes(args[1]), ensure_ascii=False) + "\n")
        return 0
    if len(args) != 1:
        sys.stderr.write("쓰는 법: python tools/phase4_scenes.py <바탕 폴더>\n"
                         "        python tools/phase4_scenes.py --sg <바탕 폴더>\n")
        return 2
    sys.stdout.write(json.dumps(make_scenes(args[0]), ensure_ascii=False) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
