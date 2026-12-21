"""Phase 5(색 범주) 시험용 합성 장면을 만듭니다(docs: DESIGN_P5 6.1).

    python tools/phase5_scenes.py <바탕 폴더>

<바탕 폴더>/색 범주 사진(합성)/ 아래에 사진을 쓰고, <바탕 폴더>/scene_truth.json 에 정답(물체마다 범주별 픽셀 수·비율,
스포이트로 찍을 점)을 씁니다. 경로에 한글·공백·괄호를 일부러 씁니다. 영상은 plantimg.api.write_image 로 쓰고
tools/phase3_qa.py 의 _add_png_dpi 로 600 dpi(pHYs)를 넣습니다(write_image 의 dpi 인자는 TIFF 만 받으므로
tools/phase4_scenes.py 와 같은 방법을 씁니다).

장면 ㄱ '잎두장_번짐.png'(860×940, 잎 변색·병반용): 잎 두 장(건전·황화·괴사). 깨끗한 판 '잎두장_깨끗.png' 도 씁니다.
장면 ㄴ '낟알색_번짐.png'(400×900, 종자 색 비율용): 낟알 셋(투명부·백색부). 깨끗한 판 '낟알색_깨끗.png' 도 씁니다.

정답은 깨끗한 판의 픽셀 수입니다(번짐 판의 엔진 값과는 경계 픽셀만큼 다릅니다. 시험은 0.5 %p 안을 봅니다).
표본 점은 범주마다 그 범주 정답 마스크를 1 px 테두리(거짓)로 덧대 거리 변환한 뒤 가장 깊은 픽셀의 중심
(x + 0.5, y + 0.5)입니다(덧대지 않으면 배경의 가장 깊은 점이 영상 모서리가 됩니다).
색 값은 tests/acceptance/synth.py 의 것을 그대로 씁니다(그 파일은 고치지 않음). 이 파일에는 색 숫자를 따로 적지
않습니다(장면 ㄴ 의 세 색은 아래 SEED_COLOR_SCENE 에 자료로 둠).
"""

import importlib.util
import json
import os
import sys

import numpy as np
from scipy import ndimage

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from plantimg.api import write_image  # noqa: E402

SCENE_DIR = "색 범주 사진(합성)"
DPI = 600


def _synth():
    spec = importlib.util.spec_from_file_location("plantimg_synth_p5",
                                                  os.path.join(ROOT, "tests", "acceptance", "synth.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# 장면 ㄴ 의 범주 이름과 색(배경 파랑, 투명부, 백색부). 색은 자료(장면 정의)입니다.
SEED_COLOR_SCENE = {
    "names": ["배경", "투명부", "백색부"],
    "colors": [[30, 60, 140], [196, 186, 140], [246, 244, 232]],
    # 낟알: (cx, cy, 각도), 백색부: (cx, cy, a, b) 또는 None(같은 각도)
    "grains": [((160.0, 200.0, 20.0), (150.0, 195.0, 40.0, 26.0)),
               ((450.0, 200.0, -10.0), None),
               ((740.0, 200.0, 35.0), (750.0, 190.0, 50.0, 30.0))],
}


def _phase3_tool():
    spec = importlib.util.spec_from_file_location("plantimg_phase3_qa_p5", os.path.join(ROOT, "tools", "phase3_qa.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _write_png(path, rgb, tool):
    write_image(path, rgb)
    tool._add_png_dpi(path, DPI)


def leaf_scene(S):
    """장면 ㄱ: (rgb, truth, names, 물체 마스크 목록)."""
    shape = (860, 940)
    names = ["배경", "건전", "황화", "괴사"]
    colors = dict(S.C02_COLORS)
    truth = np.zeros(shape, np.int64)
    leaf_a = S.ellipse_mask(shape, 470.0, 210.0, 430.0, 160.0, 0.0)
    y_a = np.zeros(shape, bool)
    n_a = np.zeros(shape, bool)
    for cx, cy, a, b, ang in [(250.0, 190.0, 70.0, 45.0, 15.0), (470.0, 250.0, 90.0, 50.0, -10.0),
                              (690.0, 180.0, 75.0, 55.0, 30.0), (560.0, 120.0, 40.0, 28.0, 0.0)]:
        y_a |= S.ellipse_mask(shape, cx, cy, a, b, ang)
    for cx, cy, a, b, ang in [(250.0, 190.0, 38.0, 22.0, 15.0), (470.0, 250.0, 52.0, 26.0, -10.0),
                              (690.0, 180.0, 40.0, 30.0, 30.0)]:
        n_a |= S.ellipse_mask(shape, cx, cy, a, b, ang)
    leaf_b = S.ellipse_mask(shape, 470.0, 640.0, 400.0, 140.0, -4.0)
    y_b = np.zeros(shape, bool)
    for cx, cy, a, b, ang in [(300.0, 640.0, 60.0, 40.0, 20.0), (620.0, 610.0, 80.0, 45.0, -15.0)]:
        y_b |= S.ellipse_mask(shape, cx, cy, a, b, ang)
    n_b = S.ellipse_mask(shape, 460.0, 690.0, 45.0, 30.0, 0.0)
    for leaf, y, n in ((leaf_a, y_a, n_a), (leaf_b, y_b, n_b)):
        truth[leaf] = 1
        truth[leaf & y] = 2
        truth[leaf & n] = 3
    return S._paint(truth, names, colors), truth, names, [leaf_a, leaf_b]


def seed_scene(S):
    """장면 ㄴ: (rgb, truth, names, 물체 마스크 목록)."""
    shape = (400, 900)
    names = list(SEED_COLOR_SCENE["names"])
    colors = {n: tuple(c) for n, c in zip(names, SEED_COLOR_SCENE["colors"])}
    truth = np.zeros(shape, np.int64)
    grains = []
    for (cx, cy, ang), white in SEED_COLOR_SCENE["grains"]:
        g = S.ellipse_mask(shape, cx, cy, 120.0, 60.0, ang)
        truth[g] = 1
        if white is not None:
            wcx, wcy, wa, wb = white
            truth[g & S.ellipse_mask(shape, wcx, wcy, wa, wb, ang)] = 2
        grains.append(g)
    return S._paint(truth, names, colors), truth, names, grains


def deepest(mask):
    """마스크에서 가장자리까지 가장 먼 픽셀의 중심 (x + 0.5, y + 0.5)와 그 거리."""
    pad = np.pad(mask, 1, constant_values=False)
    d = ndimage.distance_transform_edt(pad)[1:-1, 1:-1]
    y, x = np.unravel_index(int(np.argmax(d)), d.shape)
    return float(x) + 0.5, float(y) + 0.5, float(d[y, x])


def truth_objects(truth, names, masks):
    out = []
    for m in masks:
        area = int(m.sum())
        ys, xs = np.nonzero(m)
        px = {n: int((truth[m] == k).sum()) for k, n in enumerate(names) if k}
        out.append({"centroid": [float(xs.mean()) + 0.5, float(ys.mean()) + 0.5], "area_px": area, "px": px,
                    "pct": {n: 100.0 * v / area for n, v in px.items()}})
    return out


def make(base):
    """장면을 만들고 정답 dict 를 돌려줍니다(scene_truth.json 에도 씀)."""
    S = _synth()
    tool = _phase3_tool()
    folder = os.path.join(base, SCENE_DIR)
    os.makedirs(folder, exist_ok=True)
    out = {}
    for key, maker, stem, recipe, degrade_args in (
            ("leaf", leaf_scene, "잎두장", "leaf_lesion", (S.C02_DEGRADE[0], S.C02_DEGRADE[1], S.SEED + 1)),
            ("seed", seed_scene, "낟알색", "seed_color", (1.0, 3.0, S.SEED + 2))):
        rgb, truth, names, masks = maker(S)
        blurred = S.degrade(rgb, *degrade_args)
        file_name = "%s_번짐.png" % stem
        clean_name = "%s_깨끗.png" % stem
        _write_png(os.path.join(folder, file_name), blurred, tool)
        _write_png(os.path.join(folder, clean_name), rgb, tool)
        points = {}
        for k, n in enumerate(names):
            x, y, _ = deepest(truth == k)
            points[n] = [x, y]
        out[key] = {"file": "%s/%s" % (SCENE_DIR, file_name), "clean_file": "%s/%s" % (SCENE_DIR, clean_name),
                    "width": int(rgb.shape[1]), "height": int(rgb.shape[0]), "dpi": DPI, "recipe": recipe,
                    "categories": list(names), "points": points,
                    "objects": truth_objects(truth, names, masks)}
    with open(os.path.join(base, "scene_truth.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
        f.write("\n")
    return out


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    # '-' 로 시작하는 인자는 폴더로 받지 않습니다(검증 재수정 N5: '--help' 를 주면 그 이름의 폴더가 생겼음)
    if len(argv) == 1 and argv[0] in ("-h", "--help"):
        print("쓰는 법: python tools/phase5_scenes.py <바탕 폴더>", file=sys.stdout)
        return 0
    if len(argv) != 1 or argv[0].startswith("-"):
        print("쓰는 법: python tools/phase5_scenes.py <바탕 폴더>", file=sys.stderr)
        return 2
    truth = make(os.path.abspath(argv[0]))
    for key, t in truth.items():
        print(key, t["file"], [(o["area_px"], {n: round(v, 4) for n, v in o["pct"].items()}) for o in t["objects"]])
    return 0


if __name__ == "__main__":
    sys.exit(main())
