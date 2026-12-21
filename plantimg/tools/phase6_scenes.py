"""Phase 6(부분 영역) 시험용 합성 장면을 만듭니다(Phase 6 설계 7.3).

    python tools/phase6_scenes.py <바탕 폴더>

<바탕 폴더>/부분 영역 사진(합성)/ 아래에 사진 셋을 쓰고, <바탕 폴더>/scene_truth_p6.json 에 참값을 씁니다.
영상은 plantimg.api.write_image 로 쓰고 tools/phase3_qa.py 의 _add_png_dpi 로 600 dpi(pHYs)를 넣습니다
(tools/phase5_scenes.py 와 같은 방법). 사진은 결과 폴더가 아닌 시험 임시 폴더에 씁니다.

장면
  '배 낟알(색).png'    : tests/acceptance/synth.py 의 scene_c01_grain_embryo() 그대로(420×760, 낟알 셋, 배 색 (176,128,64)).
                         참값: 낟알마다 낟알·배 픽셀 수, 배면적비, 전체 배면적비.
  '배 낟알(그리기).png': 같은 낟알 셋이지만 배를 배유와 같은 색으로 칠한 장면(색으로는 배를 찾지 못함).
                         참값: 낟알 픽셀 수와, 낟알마다 그릴 정수 꼭짓점 직사각형(낟알 안)과 그 넓이.
  '줄기 단면.png'      : scene_c03_stem_section() 그대로(620×660). 참값: 바깥(안쪽 전체)·강 픽셀 수, 강면적비.
표본 점은 범주마다 그 범주 정답 마스크를 1 px 테두리(거짓)로 덧대 거리 변환한 뒤 가장 깊은 픽셀의 중심입니다
(tools/phase5_scenes.deepest 와 같음). 줄기 단면의 점 이름은 레시피 범주 이름('배경', '조직')과 화면에서 더할
'염색 조직'입니다.
실제 사진 C01·C03 은 tests/fixtures·samples 에 없어 대조하지 못했습니다(합성 참값만).
"""

import importlib.util
import json
import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from plantimg.api import write_image  # noqa: E402

SCENE_DIR = "부분 영역 사진(합성)"
TRUTH_FILE = "scene_truth_p6.json"
DPI = 600
COLOR_FILE = "배 낟알(색).png"
DRAW_FILE = "배 낟알(그리기).png"
STEM_FILE = "줄기 단면.png"


def _load(name, rel):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, *rel))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _write_png(path, rgb, p3):
    write_image(path, rgb)
    p3._add_png_dpi(path, DPI)


def _rect_inside(mask, cx, cy, half_w, half_h):
    """(cx, cy) 둘레의 정수 꼭짓점 직사각형 [x0, x1) × [y0, y1) 이 mask 안에 다 들어가면 꼭짓점 목록과 넓이."""
    x0, x1 = int(round(cx - half_w)), int(round(cx + half_w))
    y0, y1 = int(round(cy - half_h)), int(round(cy + half_h))
    assert mask[y0:y1, x0:x1].all(), "직사각형이 낟알 밖으로 나갔습니다"
    return [[x0, y0], [x1, y0], [x1, y1], [x0, y1]], (x1 - x0) * (y1 - y0)


def make(base):
    """장면 셋을 base 에 만들고 참값 dict 를 돌려줍니다(파일 경로 'path' 포함)."""
    S = _load("plantimg_synth_p6", ("tests", "acceptance", "synth.py"))
    p5 = _load("plantimg_phase5_scenes_p6", ("tools", "phase5_scenes.py"))
    p3 = _load("plantimg_phase3_qa_p6", ("tools", "phase3_qa.py"))
    folder = os.path.join(str(base), SCENE_DIR)
    os.makedirs(folder, exist_ok=True)
    out = {"dpi": DPI, "mm_per_px": 25.4 / DPI}

    # 1) 배 낟알(색)
    c01 = S.scene_c01_grain_embryo()
    names = c01["names"]
    truth = c01["truth"]
    points = {}
    for k, n in enumerate(names):
        x, y, _ = p5.deepest(truth == k)
        points[n] = [x, y]
    grains = []
    for g in c01["grains"]:
        grains.append({"grain_px": g["낟알"], "embryo_px": g["배"], "center": list(g["center"]),
                       "embryo_pct": 100.0 * g["배"] / g["낟알"],
                       "rest_pct": 100.0 * g["배"] / (g["낟알"] - g["배"])})
    total = 100.0 * sum(g["embryo_px"] for g in grains) / sum(g["grain_px"] for g in grains)
    path = os.path.join(folder, COLOR_FILE)
    _write_png(path, c01["rgb"], p3)
    out["color"] = {"file": SCENE_DIR + "/" + COLOR_FILE, "path": path, "shape": list(truth.shape),
                    "names": names, "points": points, "grains": grains, "total_embryo_pct": total}

    # 2) 배 낟알(그리기): 배를 배유 색으로 칠함
    flat = np.where(truth == names.index("배"), names.index("배유"), truth)
    rgb = S._paint(flat, names, c01["colors"])
    grain_mask = flat != names.index("배경")
    from scipy import ndimage
    lab, n = ndimage.label(grain_mask)
    rects = []
    for g in c01["grains"]:
        cx, cy = g["center"]
        k = int(lab[int(cy), int(cx)])
        rect, area = _rect_inside(lab == k, cx, cy, 20, 15)
        rects.append({"center": [cx, cy], "points": rect, "area_px": area})
    draw_points = {}
    for nm in ("배경", "배유"):
        x, y, _ = p5.deepest(flat == names.index(nm))
        draw_points[nm] = [x, y]
    path = os.path.join(folder, DRAW_FILE)
    _write_png(path, rgb, p3)
    out["draw"] = {"file": SCENE_DIR + "/" + DRAW_FILE, "path": path, "shape": list(flat.shape),
                   "points": draw_points, "grains": [{"grain_px": g["낟알"], "center": list(g["center"])}
                                                     for g in c01["grains"]],
                   "rects": rects}

    # 3) 줄기 단면
    c03 = S.scene_c03_stem_section()
    t3 = c03["truth"]
    n3 = c03["names"]
    pts = {"배경": None, "조직": None, "염색 조직": None}
    for name, src in (("배경", "배경"), ("조직", "옅은조직"), ("염색 조직", "진한조직")):
        mask = t3 == n3.index(src)
        if name == "배경":
            # 강도 배경색이므로 바깥 배경(영상 모서리 쪽)에서 찍습니다
            mask = mask & ~ndimage.binary_fill_holes(t3 != n3.index("배경"))
        x, y, _ = p5.deepest(mask)
        pts[name] = [x, y]
    path = os.path.join(folder, STEM_FILE)
    _write_png(path, c03["rgb"], p3)
    out["stem"] = {"file": SCENE_DIR + "/" + STEM_FILE, "path": path, "shape": list(t3.shape), "points": pts,
                   "outer_px": c03["n_inside"], "lumen_px": c03["n_lumen"],
                   "lumen_pct": 100.0 * c03["n_lumen"] / c03["n_inside"]}

    record = json.loads(json.dumps(out, ensure_ascii=False))
    for key in ("color", "draw", "stem"):
        record[key].pop("path", None)
    with open(os.path.join(str(base), TRUTH_FILE), "w", encoding="utf-8") as f:
        json.dump(record, f, ensure_ascii=False, indent=1)
        f.write("\n")
    return out


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    # '-' 로 시작하는 인자는 폴더로 받지 않습니다(검증 재수정 N5: '--help' 를 주면 그 이름의 폴더가 생겼음)
    if len(argv) == 1 and argv[0] in ("-h", "--help"):
        print("쓰는 법: python tools/phase6_scenes.py <바탕 폴더>")
        return 0
    if len(argv) != 1 or argv[0].startswith("-"):
        print("쓰는 법: python tools/phase6_scenes.py <바탕 폴더>")
        return 2
    truth = make(argv[0])
    print("배 낟알(색) 전체 배면적비 %.4f %%" % truth["color"]["total_embryo_pct"])
    print("줄기 단면 바깥 %d, 강 %d, 강면적비 %.4f %%"
          % (truth["stem"]["outer_px"], truth["stem"]["lumen_px"], truth["stem"]["lumen_pct"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
