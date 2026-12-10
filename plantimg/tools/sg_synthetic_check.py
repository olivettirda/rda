"""추가 명세(docs/SPEC_추가_SG방식_종자형태.md) 11장 완료 기준의 사진 항목을 합성 장면으로 대신 내는 도구.

합성 장면입니다(실제 사진이 아닙니다. 사용자 결정 2026-12-10 추천 10). 만든 그림과 표에는 모두 '합성'이라고 적습니다.
samples/종자_형태 의 실제 사진이 오면 같은 항목을 그 사진으로 다시 내야 합니다.

쓰는 법(저장소 뿌리에서)
    python tools/sg_synthetic_check.py                 결과: results/sg_합성_확인/
    python tools/sg_synthetic_check.py --out <폴더>

장면
    tests/unit/thin_scenes.py 의 합성 정조 장면(paddy_scene, seed 1209. 가로 1800 × 세로 1200 px 를 600 dpi 로 봄).
    까락(폭 3 px)·지경 토막(폭 7 px)이 달린 뾰족한 낟알 13개(혼자 놓인 12개는 15° 간격, 셋에 반사광 구멍)와 맞닿은
    낟알, 테두리에 닿은 낟알, 잡티, 고리 안 낟알 등이 있습니다. 이 마스크를 검정 배경 위 낟알 색 사진(to_rgb)으로
    바꿔 600 dpi TIFF 로 쓰고(plantimg.api.write_image(…, dpi=600)), 다시 읽어 dpi 로 축척을 정해 분석합니다.

내는 것
    (가) '종자' 레시피 기본값(까락·지경 제거 끔, 붙은 물체 분리 끔)으로 분석해 기본 정의 'SG' 로 내보낸 결과 폴더
         (QA 그림에 SG 길이 선·폭 선, 개체별 결과표 맨 끝에 SG 여섯 열). 같은 장면을 세기 4·원형(disk)으로 분석한
         결과 폴더도 하나 더 냅니다(까락이 빠진 길이 선을 보려고).
         QA 그림 아래 여백에 '주의 합성 장면입니다(실제 사진이 아닙니다)' 줄을 둡니다. 이 줄은 이 도구가 결과의 경고
         목록(사본)에 더한 것이고, 계측값과 분석조건.json 의 경고 기록은 바꾸지 않습니다.
    (나) 까락·지경 제거 세기 0·2·4·6 × 요소 모양 rect·disk 마다 물체 수, SG_L 평균·표준편차(mm, n−1), 사라지는 폭,
         지운 픽셀 수, 사라진 조각 수. 표_나_세기별_SG_L.csv
    (다) 까락 달린 낟알 13개의 마스크(세기 0 으로 분석한 최종 라벨)를 0~165° 를 15° 씩(12 방향) 최근접 보간으로 돌리고,
         세기 4 로 rect·disk 각각 처리해 낟알별 SG_L 의 범위(최댓값 − 최솟값). 돌린 뒤 물체가 여럿이면 넓이가 가장
         큰 물체(몸통)를 잽니다. 표_다_회전별_SG_L_범위.csv
    표_합성_확인.txt 에 (가)~(다)의 표를 글로 모읍니다. CSV 는 utf-8-sig 입니다.
"""

import argparse
import csv
import datetime
import hashlib
import importlib.util
import math
import os
import sys

import cv2
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from plantimg.api import analyze_image, measure_objects_sg, read_image, write_image  # noqa: E402
from plantimg.export import export_results  # noqa: E402
from plantimg.pipeline import separate_objects  # noqa: E402
from plantimg.scale import mm_per_px_from_dpi, read_dpi  # noqa: E402

__all__ = ["DPI", "OUT_DEFAULT", "SOURCE_FOLDER", "SOURCE_NAME", "SYNTHETIC_WARNING", "STRENGTHS", "KERNELS",
           "ROTATE_STRENGTH", "ANGLES", "load_scene", "write_source", "export_case", "strength_table",
           "awned_labels", "rotation_table", "run", "main"]

DPI = 600
OUT_DEFAULT = os.path.join(ROOT, "results", "sg_합성_확인")
SOURCE_FOLDER = "원본 사진 (합성)"
SOURCE_NAME = "정조 합성 장면 600dpi.tif"
RESULT_FOLDER = "결과 (합성)"
RECIPE_NAME = "종자 형태 합성 확인"
STRENGTHS = (0, 2, 4, 6)
KERNELS = ("rect", "disk")
ROTATE_STRENGTH = 4
ANGLES = tuple(range(0, 180, 15))
NOW = datetime.datetime(2026, 12, 10, 12, 0, 0)
# QA 그림 아래 여백에 쓰는 주의 줄(결과의 경고 목록 사본에만 더함)
SYNTHETIC_WARNING = {
    "code": "synthetic_scene",
    "level": "info",
    "message": "합성 장면입니다. 실제 사진이 아닙니다.",
    "advice": "실제 사진(samples/종자_형태)이 오면 같은 도구로 다시 내 주십시오.",
    "banner": "합성 장면입니다(실제 사진이 아닙니다)",
    "details": {},
}


def _thin_scenes():
    path = os.path.join(ROOT, "tests", "unit", "thin_scenes.py")
    spec = importlib.util.spec_from_file_location("sg_check_thin_scenes", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_scene():
    """합성 정조 장면. 돌려주는 값: (mask, rgb, info). info 는 paddy_scene 의 것(혼자 놓인 낟알 자리 등)."""
    T = _thin_scenes()
    mask, info = T.paddy_scene()
    return mask, T.to_rgb(mask), info


def write_source(out_dir, rgb):
    """합성 장면을 600 dpi TIFF 로 쓰고 다시 읽습니다. 돌려주는 값: (경로, 다시 읽은 rgb, mm/px, dpi)."""
    folder = os.path.join(out_dir, SOURCE_FOLDER)
    path = os.path.join(folder, SOURCE_NAME)
    write_image(path, rgb, dpi=DPI)
    back = read_image(path)
    dpi = read_dpi(path)
    return path, back, mm_per_px_from_dpi(dpi), dpi


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def export_case(out_dir, path, rgb, mm_per_px, settings=None, recipe_name=RECIPE_NAME):
    """사진 하나를 분석해 기본 정의 'SG' 로 내보냅니다. 돌려주는 값: (export_results 결과, 분석 결과)."""
    res = analyze_image(rgb, auto=True, mm_per_px=mm_per_px, recipe="종자", settings=settings)
    shown = dict(res)
    shown["warnings"] = list(res.get("warnings") or []) + [dict(SYNTHETIC_WARNING)]
    item = {"path": path, "sha256": _sha256(path), "result": shown, "user_excluded": [],
            "scale": {"mm_per_px": mm_per_px, "method": "dpi", "source": "TIFF 해상도 600 dpi(합성)"},
            "read_notes": [], "analyzed_at": NOW.isoformat(timespec="seconds"), "size_bytes": os.path.getsize(path)}
    out = export_results([item], os.path.join(out_dir, RESULT_FOLDER), recipe_name=recipe_name, definition="SG",
                         app_info={"program": "tools/sg_synthetic_check.py", "version": "합성 확인"}, now=NOW)
    return out, res


def _mean_sd(values):
    vals = [float(v) for v in values if not math.isnan(float(v))]
    if not vals:
        return float("nan"), float("nan"), 0
    n = len(vals)
    mean = math.fsum(vals) / n
    sd = math.sqrt(math.fsum((v - mean) ** 2 for v in vals) / (n - 1)) if n > 1 else float("nan")
    return mean, sd, n


def strength_table(rgb, mm_per_px):
    """(나) 세기 × 요소 모양마다 한 행. 세기 0 은 요소 모양과 상관없이 같은 결과입니다(두 행 모두 적음)."""
    rows = []
    for n in STRENGTHS:
        for k in KERNELS:
            res = analyze_image(rgb, auto=True, mm_per_px=mm_per_px, recipe="종자",
                                settings={"thin_iterations": n, "thin_kernel": k})
            L = [r["SG_L"] for r in res["sg_rows"]]
            mean, sd, used = _mean_sd(L)
            obj = res["conditions"]["objects"]
            rows.append({
                "자료": "합성",
                "세기": n,
                "요소 모양": k,
                "사라지는 폭_px": obj["thin_removed_width_px"],
                "사라지는 폭_mm": obj["thin_removed_width_mm"],
                "물체 수": len(res["rows"]),
                "SG_L 을 잰 물체 수": used,
                "SG_L 평균_mm": mean,
                "SG_L 표준편차_mm": sd,
                "지운 픽셀 수": res["counts"]["thin_removed_px"],
                "사라진 조각 수": res["counts"]["thin_removed_pieces"],
            })
    return rows


def awned_labels(labels, info):
    """세기 0 결과의 최종 라벨에서 까락 달린 낟알 13개(혼자 놓인 12개 + 칸 (4, 3)의 하나)의 번호. 각 낟알 중심의 번호를
    읽습니다(구멍 메우기를 켠 결과라 가운데에 구멍이 있던 낟알도 번호가 있습니다)."""
    centres = [(cx, cy, ang) for cx, cy, ang in info["singles"]]
    centres.append((300 * 4 + 150 + 0.2, 300 * 3 + 150 - 0.3, 135))
    out = []
    for cx, cy, ang in centres:
        k = int(labels[int(round(cy)), int(round(cx))])
        if k <= 0:
            raise ValueError("까락 낟알 (%.1f, %.1f) 의 중심에 물체 번호가 없습니다." % (cx, cy))
        out.append((k, ang))
    return out


def _rotate(obj, angle):
    """bool 마스크를 가운데를 축으로 angle 도 돌립니다(최근접 보간). 잘리지 않게 대각선 길이 + 여백의 정사각형에 둡니다."""
    h, w = obj.shape
    side = int(math.ceil(math.hypot(h, w))) + 8
    canvas = np.zeros((side, side), np.uint8)
    y0, x0 = (side - h) // 2, (side - w) // 2
    canvas[y0:y0 + h, x0:x0 + w] = obj
    c = (side - 1) / 2.0
    m = cv2.getRotationMatrix2D((c, c), float(angle), 1.0)
    return cv2.warpAffine(canvas, m, (side, side), flags=cv2.INTER_NEAREST, borderValue=0).astype(bool)


def rotation_table(labels, grains, mm_per_px):
    """(다) 낟알마다 12 방향의 SG_L(px)과 요소 모양별 범위. 돌려주는 값: 낟알마다 dict 의 목록."""
    rows = []
    for k, ang in grains:
        ys, xs = np.nonzero(labels == k)
        obj = labels[ys.min():ys.max() + 1, xs.min():xs.max() + 1] == k
        row = {"자료": "합성", "물체 번호": k, "처음 방향(°)": ang, "넓이_px(세기 0)": int(obj.sum())}
        for kernel in KERNELS:
            values = []
            for a in ANGLES:
                rot = _rotate(obj, a)
                sep = separate_objects(rot, recipe="종자", mm_per_px=mm_per_px,
                                       settings={"thin_iterations": ROTATE_STRENGTH, "thin_kernel": kernel})
                lab = sep["labels"]
                if sep["n_objects"] == 0:
                    values.append(float("nan"))
                    continue
                areas = np.bincount(lab.ravel())[1:]
                body = int(np.argmax(areas)) + 1
                (r,) = measure_objects_sg(None, labels=np.where(lab == body, 1, 0).astype(np.int32))
                values.append(float(r["SG_L"]))
            row[kernel] = values
            row["%s 최소_px" % kernel] = min(values)
            row["%s 최대_px" % kernel] = max(values)
            row["%s 범위_px" % kernel] = max(values) - min(values)
            row["%s 범위_mm" % kernel] = (max(values) - min(values)) * mm_per_px
        rows.append(row)
    return rows


# ---------------------------------------------------------------------------
# 쓰기
# ---------------------------------------------------------------------------

def _cell(v):
    if isinstance(v, float):
        return "" if math.isnan(v) else repr(v)
    if v is None:
        return ""
    return str(v)


def _write_csv(path, header, rows):
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(header)
        for r in rows:
            w.writerow([_cell(r.get(h)) for h in header])


def _fmt(v, nd=4):
    if v is None:
        return "-"
    if isinstance(v, float):
        return "-" if math.isnan(v) else ("%." + str(nd) + "f") % v
    return str(v)


STRENGTH_HEADER = ["자료", "세기", "요소 모양", "사라지는 폭_px", "사라지는 폭_mm", "물체 수", "SG_L 을 잰 물체 수",
                   "SG_L 평균_mm", "SG_L 표준편차_mm", "지운 픽셀 수", "사라진 조각 수"]
ROTATION_HEADER = (["자료", "물체 번호", "처음 방향(°)", "넓이_px(세기 0)"]
                   + ["%s %s" % (k, s) for k in KERNELS for s in ("최소_px", "최대_px", "범위_px", "범위_mm")])


def run(out_dir):
    """(가)~(다)를 모두 내고 결과 dict 를 돌려줍니다."""
    os.makedirs(out_dir, exist_ok=True)
    mask, rgb, info = load_scene()
    path, back, s, dpi = write_source(out_dir, rgb)
    base_out, base_res = export_case(out_dir, path, back, s)
    thin_out, thin_res = export_case(out_dir, path, back, s, settings={"thin_iterations": 4, "thin_kernel": "disk"},
                                     recipe_name=RECIPE_NAME + " 세기4 원형")
    strength = strength_table(back, s)
    grains = awned_labels(base_res["labels"], info)
    rotation = rotation_table(base_res["labels"], grains, s)
    _write_csv(os.path.join(out_dir, "표_나_세기별_SG_L.csv"), STRENGTH_HEADER, strength)
    _write_csv(os.path.join(out_dir, "표_다_회전별_SG_L_범위.csv"), ROTATION_HEADER, rotation)
    text = _report_text(out_dir, path, back.shape, dpi, s, base_out, base_res, thin_out, thin_res, strength, rotation)
    with open(os.path.join(out_dir, "표_합성_확인.txt"), "w", encoding="utf-8-sig", newline="\r\n") as f:
        f.write(text)
    return {"source": path, "dpi": dpi, "mm_per_px": s, "base": (base_out, base_res), "thin": (thin_out, thin_res),
            "strength": strength, "rotation": rotation, "grains": grains, "text": text}


def _report_text(out_dir, path, shape, dpi, s, base_out, base_res, thin_out, thin_res, strength, rotation):
    """표_합성_확인.txt 의 글. 폴더는 out_dir 기준 상대 경로로 적습니다(다른 PC 로 옮겨도 읽히게)."""
    lines = ["[합성] SG 방식 합성 확인(추가 명세 11장 완료 기준의 사진 항목을 합성 장면으로 대신함)",
             "장면: %s (가로 %d × 세로 %d px, 다시 읽은 dpi %s, %.6f mm/px). 실제 사진이 아닙니다." % (
                 os.path.relpath(path, out_dir), shape[1], shape[0], dpi, s), ""]
    for title, out, res in (("(가) 종자 레시피 기본값(까락·지경 제거 끔), 기본 정의 SG", base_out, base_res),
                            ("(가') 같은 장면, 까락·지경 제거 세기 4·원형", thin_out, thin_res)):
        lines.append("[합성] " + title)
        folder = os.path.relpath(out["folder"], out_dir)
        lines.append("  결과 폴더: %s" % folder)
        lines.append("  QA 그림: %s" % os.path.join(folder, "QA"))
        lines.append("  물체 %d개. 번호 | 길이_SG_mm | 폭_SG_mm | 장폭비_SG | 면적_SG_mm2 | 둘레_SG_mm | 원형도_SG" % len(
            res["rows"]))
        for r in res["sg_rows"]:
            lines.append("  %3d | %s | %s | %s | %s | %s | %s" % (
                r["label"], _fmt(r["SG_L"]), _fmt(r["SG_W"]), _fmt(r["SG_LWR"], 3), _fmt(r["SG_AS"]),
                _fmt(r["SG_PL"]), _fmt(r["SG_CS"], 3)))
        lines.append("")
    lines.append("[합성] (나) 까락·지경 제거 세기 × 요소 모양: 물체 수와 SG_L 평균·표준편차(mm, n−1)")
    lines.append("  세기 | 모양 | 사라지는 폭 | 물체 수 | SG_L 평균 | SG_L 표준편차 | 지운 픽셀 | 사라진 조각")
    for r in strength:
        width = "-" if r["사라지는 폭_px"] is None else "%d px = %.3f mm" % (r["사라지는 폭_px"], r["사라지는 폭_mm"])
        lines.append("  %d | %s | %s | %d | %s | %s | %d | %d" % (
            r["세기"], r["요소 모양"], width, r["물체 수"], _fmt(r["SG_L 평균_mm"]), _fmt(r["SG_L 표준편차_mm"]),
            r["지운 픽셀 수"], r["사라진 조각 수"]))
    lines.append("")
    lines.append("[합성] (다) 까락 달린 낟알 %d개를 0~165° 15° 씩 돌려(최근접 보간) 세기 %d 로 처리한 낟알별 SG_L 범위"
                 % (len(rotation), ROTATE_STRENGTH))
    lines.append("  번호 | 처음 방향 | rect 최소~최대(범위) px | disk 최소~최대(범위) px")
    for r in rotation:
        lines.append("  %3d | %3d° | %.2f~%.2f (%.2f) | %.2f~%.2f (%.2f)" % (
            r["물체 번호"], r["처음 방향(°)"], r["rect 최소_px"], r["rect 최대_px"], r["rect 범위_px"],
            r["disk 최소_px"], r["disk 최대_px"], r["disk 범위_px"]))
    for k in KERNELS:
        ranges = [r["%s 범위_px" % k] for r in rotation]
        lines.append("  %s: 범위 평균 %.2f px(%.3f mm), 최대 %.2f px(%.3f mm)" % (
            k, float(np.mean(ranges)), float(np.mean(ranges)) * s, max(ranges), max(ranges) * s))
    lines.append("")
    return "\n".join(lines)


def main(argv=None):
    p = argparse.ArgumentParser(description="SG 방식 합성 확인(추가 명세 11장의 사진 항목을 합성 장면으로 대신)")
    p.add_argument("--out", default=OUT_DEFAULT, help="결과 폴더(기본: results/sg_합성_확인)")
    args = p.parse_args(argv)
    got = run(args.out)
    print(got["text"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
