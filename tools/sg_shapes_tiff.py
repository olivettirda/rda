"""SmartGrain 대조용 도형 TIFF 와 도형별 SG 값(추가 명세 docs/SPEC_추가_SG방식_종자형태.md 9장 프롬프트 1).

합성 도형입니다(실제 사진이 아닙니다). SmartGrain 에 넣어 그 출력과 우리 SG_ 값을 견주려고 만듭니다. 물체 분리의
영향 없이 계측 정의만 견주게 해 줍니다(9장).

쓰는 법(저장소 뿌리에서)
    python tools/sg_shapes_tiff.py                 결과: results/sg_대조용_도형/
    python tools/sg_shapes_tiff.py --out <폴더>     다른 폴더에 씁니다(폴더가 없으면 만듭니다)

만드는 것
    <도형 이름>.tif          어두운 배경(BACKGROUND) 위 밝은 색 물체(OBJECT) 하나. 600 dpi 해상도 태그가 든 TIFF
                            (LZW 압축, plantimg.api.write_image(…, dpi=600)). 영상 크기는 도형마다 다릅니다.
    도형별_SG값.csv          도형마다 우리 프로그램의 SG 값(utf-8-sig). 까락 달린 낟알은 까락·지경 제거 세기 0·2·4·6·8 과
                            요소 모양 rect·disk 마다 한 줄씩 더 둡니다(remove_thin_parts 를 도형 마스크에 바로 씀).
                            길이·넓이는 mm(600 dpi = 25.4 / 600 mm/px)와 px 둘 다 적습니다. 교점중심거리(SG_DS)는
                            결과표에 넣지 않는 값이지만 SmartGrain 출력과 견주려고 이 대조표에만 둡니다.
    읽어보기.txt             이 폴더의 쓰는 법(SmartGrain 에 넣고 결과를 samples/smartgrain_manual/ 에 두는 것)

도형(추가 명세 8장 tests/unit/test_sg_shape.py 의 식과 인자 그대로. 회귀값이 있는 것은 같은 인자)
    타원_0도·타원_30도·타원_73도  반장축 80, 반단축 40(E0, E30 과 같은 영상 260 × 260, 중심 (130.3, 129.6))
    뾰족한_낟알_73도             lens 반길이 86, 반폭 39(LENS73)
    비대칭_낟알_20도             asym_grain 86, 44, 34, 0.30(ASYM20)
    까락_낟알_45도               awned 86, 39(까락 폭 3·길이 60, 지경 토막 폭 7·길이 10. AWN45_rect4·disk4 의 바탕)
    직사각형_101x41              가로 101, 세로 41 px(test_axis_aligned_rectangle)

확인하는 것(실행할 때마다, 표준 출력에 적음)
    다시 읽은 픽셀이 쓴 픽셀과 같은지, 다시 읽은 dpi 가 (600, 600) 인지, 우리 처리 흐름(analyze_image, 종자 레시피,
    자동 임계값)으로 분석한 물체 마스크가 그린 도형과 같은지.
"""

import argparse
import csv
import math
import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from plantimg.api import analyze_image, measure_objects_sg, read_image, remove_thin_parts, write_image  # noqa: E402
from plantimg.scale import read_dpi  # noqa: E402

__all__ = ["DPI", "MM_PER_PX", "BACKGROUND", "OBJECT", "OUT_DEFAULT", "CSV_NAME", "README_NAME", "CSV_HEADER",
           "THIN_SETTINGS", "SG_SHAPES", "shape_masks", "to_rgb", "make_shapes", "main"]

DPI = 600
MM_PER_PX = 25.4 / DPI
# 칠하는 물감 색(그림 위 표시 색이 아니라 '사진'의 재료입니다. DESIGN 8장 2번)
BACKGROUND = (12, 12, 14)
OBJECT = (214, 190, 140)
OUT_DEFAULT = os.path.join(ROOT, "results", "sg_대조용_도형")
CSV_NAME = "도형별_SG값.csv"
README_NAME = "읽어보기.txt"
# 까락 달린 낟알에 더 적는 까락·지경 제거 설정(세기, 요소 모양). 세기 0 은 모든 도형에 적습니다.
THIN_SETTINGS = [(n, k) for n in (2, 4, 6, 8) for k in ("rect", "disk")]
SG_SHAPES = ("타원_0도", "타원_30도", "타원_73도", "뾰족한_낟알_73도", "비대칭_낟알_20도", "까락_낟알_45도", "직사각형_101x41")
AWNED = "까락_낟알_45도"

CSV_HEADER = ["자료", "도형", "파일", "가로_px", "세로_px", "dpi", "까락·지경 제거 세기", "요소 모양",
              "길이_SG_mm", "폭_SG_mm", "장폭비_SG", "면적_SG_mm2", "둘레_SG_mm", "원형도_SG", "교점중심거리_SG_mm(대조용)",
              "길이_SG_px", "폭_SG_px", "면적_SG_px2", "둘레_SG_px", "교점중심거리_SG_px(대조용)"]


# ---------------------------------------------------------------------------
# 도형(추가 명세 8장의 식 그대로)
# ---------------------------------------------------------------------------

def _uv(h, w, cx, cy, angle_deg):
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float64)
    th = np.deg2rad(angle_deg)
    dx, dy = xx - cx, yy - cy
    return dx * np.cos(th) + dy * np.sin(th), -dx * np.sin(th) + dy * np.cos(th)


def _ellipse(h, w, cx, cy, a, b, angle_deg):
    u, v = _uv(h, w, cx, cy, angle_deg)
    return (u / a) ** 2 + (v / b) ** 2 <= 1.0


def _lens(h, w, cx, cy, a, b, angle_deg):
    u, v = _uv(h, w, cx, cy, angle_deg)
    t = u / a
    return (np.abs(t) <= 1.0) & (np.abs(v) <= b * (1.0 - t ** 2))


def _asym_grain(h, w, cx, cy, a, bt, bb, skew, angle_deg):
    u, v = _uv(h, w, cx, cy, angle_deg)
    t = np.clip(u / a, -1.0, 1.0)
    base = np.maximum(1.0 - t ** 2, 0.0) ** 0.6
    return (np.abs(u) <= a) & (v <= bt * base * (1.0 + skew * t)) & (v >= -bb * base * (1.0 - skew * t))


def _awned(h, w, cx, cy, a, b, angle_deg, awn_len=60.0, awn_w=3.0, ped_len=10.0, ped_w=7.0):
    u, v = _uv(h, w, cx, cy, angle_deg)
    t = u / a
    body = (np.abs(t) <= 1.0) & (np.abs(v) <= b * (1.0 - t ** 2))
    awn = (u >= a - 6.0) & (u <= a + awn_len) & (np.abs(v) <= awn_w / 2.0)
    ped = (u <= -a + 6.0) & (u >= -a - ped_len) & (np.abs(v) <= ped_w / 2.0)
    return body | awn | ped


def shape_masks():
    """{도형 이름: bool 마스크} (SG_SHAPES 순서)."""
    rect = np.zeros((80, 140), bool)
    rect[20:61, 20:121] = True
    return {
        "타원_0도": _ellipse(260, 260, 130.3, 129.6, 80, 40, 0),
        "타원_30도": _ellipse(260, 260, 130.3, 129.6, 80, 40, 30),
        "타원_73도": _ellipse(260, 260, 130.3, 129.6, 80, 40, 73),
        "뾰족한_낟알_73도": _lens(420, 420, 210.2, 209.7, 86, 39, 73),
        "비대칭_낟알_20도": _asym_grain(420, 420, 210.2, 209.7, 86, 44, 34, 0.30, 20),
        AWNED: _awned(420, 420, 210.2, 209.7, 86, 39, 45),
        "직사각형_101x41": rect,
    }


def to_rgb(mask):
    rgb = np.empty(mask.shape + (3,), np.uint8)
    rgb[...] = BACKGROUND
    rgb[mask] = OBJECT
    return rgb


# ---------------------------------------------------------------------------
# 만들기
# ---------------------------------------------------------------------------

def _row(name, file_name, mask, n, kernel):
    m = mask if n == 0 else remove_thin_parts(mask, n, kernel)
    (mm,) = measure_objects_sg(m, mm_per_px=MM_PER_PX)
    (px,) = measure_objects_sg(m)
    return ["합성 도형", name, file_name, mask.shape[1], mask.shape[0], DPI, n, "-" if n == 0 else kernel,
            mm["SG_L"], mm["SG_W"], mm["SG_LWR"], mm["SG_AS"], mm["SG_PL"], mm["SG_CS"], mm["SG_DS"],
            px["SG_L"], px["SG_W"], px["SG_AS"], px["SG_PL"], px["SG_DS"]]


def _csv_value(v):
    if isinstance(v, float):
        return "" if math.isnan(v) else repr(v)
    return str(v)


README_TEXT = """SmartGrain 대조용 도형(합성)

이 폴더의 TIFF 는 tools/sg_shapes_tiff.py 가 만든 합성 도형입니다(실제 사진이 아닙니다).
어두운 배경 위에 밝은 물체 하나가 있고, 600 dpi 해상도 정보가 들어 있습니다.

쓰는 법(추가 명세 9장)
1) 이 TIFF 들을 SmartGrain 에 넣어 분석합니다. 실행 파일은 실행만 하고 내부를 분석하지 않습니다.
2) SmartGrain 이 내보낸 결과(CSV)와 결과 화면 캡처, 쓴 설정을 samples/smartgrain_manual/ 에 넣습니다
   (사진이름.csv, 사진이름_결과화면.png, 설정.txt).
3) 도형별_SG값.csv 의 우리 값과 견줍니다. 길이·넓이는 mm(25.4 / 600 mm/px)와 px 둘 다 적었습니다.
   교점중심거리(SG_DS)는 결과표에는 넣지 않는 값이고, 이 대조표에만 둡니다.
   까락 달린 낟알은 까락·지경 제거 세기 0·2·4·6·8 과 요소 모양 rect·disk 마다 한 줄씩 있습니다.
"""


def make_shapes(out_dir):
    """도형 TIFF, CSV, 읽어보기를 out_dir 에 씁니다. 돌려주는 값: (CSV 행 목록, 확인 목록)."""
    os.makedirs(out_dir, exist_ok=True)
    rows = []
    checks = []
    for name, mask in shape_masks().items():
        file_name = name + ".tif"
        path = os.path.join(out_dir, file_name)
        rgb = to_rgb(mask)
        write_image(path, rgb, dpi=DPI)
        back = read_image(path)
        res = analyze_image(back, auto=True, mm_per_px=MM_PER_PX, recipe="종자")
        checks.append({
            "도형": name,
            "픽셀 같음": bool(np.array_equal(back, rgb)),
            "dpi": read_dpi(path),
            "물체 수": len(res["rows"]),
            "분석 마스크 같음": bool(np.array_equal(res["labels"] > 0, mask)),
        })
        rows.append(_row(name, file_name, mask, 0, None))
        if name == AWNED:
            rows.extend(_row(name, file_name, mask, n, k) for n, k in THIN_SETTINGS)
    with open(os.path.join(out_dir, CSV_NAME), "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(CSV_HEADER)
        for r in rows:
            w.writerow([_csv_value(v) for v in r])
    with open(os.path.join(out_dir, README_NAME), "w", encoding="utf-8-sig", newline="\r\n") as f:
        f.write(README_TEXT)
    return rows, checks


def main(argv=None):
    p = argparse.ArgumentParser(description="SmartGrain 대조용 도형 TIFF(600 dpi, 합성)와 도형별 SG 값 CSV 를 만듭니다.")
    p.add_argument("--out", default=OUT_DEFAULT, help="결과 폴더(기본: results/sg_대조용_도형)")
    args = p.parse_args(argv)
    rows, checks = make_shapes(args.out)
    print("[합성] 대조용 도형 %d개, CSV %d행을 '%s' 에 썼습니다." % (len(checks), len(rows), args.out))
    ok = True
    for c in checks:
        good = c["픽셀 같음"] and c["dpi"] == (float(DPI), float(DPI)) and c["물체 수"] == 1 and c["분석 마스크 같음"]
        ok &= good
        print("  %-12s 다시 읽은 픽셀 같음 %s | dpi %s | 물체 %d | 분석 마스크 = 그린 도형 %s"
              % (c["도형"], c["픽셀 같음"], c["dpi"], c["물체 수"], c["분석 마스크 같음"]))
    print("  길이_SG_mm / 폭_SG_mm(세기 0):")
    for r in rows:
        if r[6] == 0:
            print("    %-12s %.4f / %.4f" % (r[1], r[8], r[9]))
    if not ok:
        print("확인하지 못한 것이 있습니다(위 줄 참고).")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
