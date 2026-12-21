"""ImageJ 'Analyze Particles' 결과와 이 프로그램의 결과를 물체마다 짝지어 견주는 도구입니다(docs/PROMPTS.md Phase 9 의 1·2).

쓰는 법(저장소 뿌리에서)
    python tools/imagej_crosscheck.py <사진> <ImageJ 결과 CSV> --recipe <레시피>
                                      [--dpi <수> | --mm-per-px <수>] [--threshold otsu|triangle|<수>]
                                      [--set <설정>=<값> ...] [--max-dist <px>] [--out <결과 상위 폴더>]

    <사진>            ImageJ 로 잰 것과 같은 사진 파일(PNG·TIFF·JPEG·BMP). 읽기만 합니다.
    <ImageJ 결과 CSV> ImageJ 의 Results 창을 File > Save As 로 저장한 파일(.csv 쉼표, .xls·.txt 탭 모두 받음).
                      Analyze > Set Measurements 에서 고른 열 가운데 아래 '견주는 항목'에 든 것만 견줍니다.
                      짝을 지으려면 X·Y(Centroid) 또는 XM·YM(Center of mass)이 있어야 합니다.
    --recipe          레시피 id(seed_shape 등), 화면의 레시피 이름('종자 형태' 등) 또는 내 레시피 .json 경로.
                      표본색 레시피는 표본색을 찍어 저장한 내 레시피 .json 이어야 합니다.
    --dpi, --mm-per-px  ImageJ 의 Analyze > Set Scale 과 같은 축척(단위 mm). ImageJ 결과가 픽셀 단위이면 주지 않습니다.
                      둘을 함께 주지 않습니다. 이 축척으로 이 프로그램도 잽니다.
    --threshold       자동 임계값 레시피의 방법(기본: 레시피의 기본 방법). 수를 주면 수동 값입니다.
    --set             레시피 설정 덮어쓰기(여러 번 줄 수 있음). 이름은 split, fill, exclude_edges, min_area_px,
                      min_area_mm2, thin_iterations, thin_kernel. 예: --set min_area_px=50 --set exclude_edges=false
    --max-dist        짝을 짓는 무게중심 거리의 상한(px). 주지 않으면 물체마다 max(2, 이 프로그램 MinFeret 의 절반) px.
    --out             결과 폴더를 만들 상위 폴더(기본: 저장소의 results). 사진 폴더 안은 받지 않습니다.

하는 일
    1) 사진을 이 프로그램(plantimg.api.analyze_image)으로 분석합니다. 화면·일괄 처리와 같은 함수입니다.
    2) 두 결과의 물체를 무게중심 거리로 일대일 짝짓습니다. 거리가 가까운 짝부터 정하고(같으면 이 프로그램 번호,
       ImageJ 행 번호 순), 한쪽이 이미 짝이 있으면 건너뜁니다. 거리가 상한보다 먼 것은 짝이 아닙니다.
    3) 항목마다 짝 수, 평균, 평균 차이(이 프로그램 − ImageJ), 차이의 표준편차, 최대 절대 차이, 상관계수를 셉니다.
       각도(Angle, FeretAngle)는 180도 주기이므로 ImageJ 값을 이 프로그램 값에 가장 가까운 쪽(±180도)으로 옮겨 셉니다.
    4) 상대 차이가 가장 큰 짝 다섯과 짝이 없는 물체(각 쪽 넓이가 큰 순서로 다섯까지)를 그 둘레를 자른 그림으로 냅니다.
       흰·검 윤곽과 번호는 이 프로그램의 물체이고(QA 그림과 같은 표시), 흰·검 '+' 는 ImageJ 결과의 무게중심입니다.

결과 폴더 '<YYYYMMDD_HHMMSS>_ImageJ대조_<사진 이름>'
    항목별_차이.csv   항목마다 한 줄(utf-8-sig)
    항목별_차이.md    같은 표와 조건, 짝 없는 물체, 그림 목록
    짝_목록.csv       짝마다 한 줄(짝 없는 물체도 한 줄씩. utf-8-sig)
    대조조건.json     조건과 수(다시 볼 때와 시험용)
    그림/             자른 그림(PNG)

값을 맞추려고 계산식이나 임계값을 바꾸지 않습니다. 이 도구는 차이를 보고만 합니다.
차이의 흔한 원인: 물체를 고르는 방식(이 프로그램의 자동 임계값은 밝기가 아니라 배경과의 색 차이), 구멍 메우기
(ImageJ 'Include holes'), 가장자리 물체 제외('Exclude on edges'), 최소 면적('Size'), 붙은 물체 분리('Watershed').

종료 코드: 0 대조함(짝 1개 이상), 3 인자·입력 문제(결과 폴더를 만들지 않음), 4 짝이 하나도 없음(결과 폴더는 씀).
"""

import argparse
import csv
import datetime
import io
import json
import math
import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from plantimg import __version__  # noqa: E402
from plantimg import colors as _colors  # noqa: E402
from plantimg.api import analyze_image, read_image, write_image  # noqa: E402
from plantimg.export import (  # noqa: E402
    OUT_IN_SOURCE_ADVICE,
    OUT_IN_SOURCE_TEXT,
    make_export_folder,
    source_out_relation,
)
from plantimg.io import ImageNotFoundError, ImageReadError  # noqa: E402
from plantimg.pipeline import SETTING_KEYS  # noqa: E402
from plantimg.qa import draw_qa  # noqa: E402
from plantimg.recipes import (  # noqa: E402
    BUILTIN_ORDER,
    PART_RECIPE_ORDER,
    RecipeError,
    list_recipes,
    load_part_recipe,
    load_recipe,
)

__all__ = [
    "ITEMS",
    "ITEM_NAMES",
    "SCORE_ITEMS",
    "PAIR_KEYS",
    "EXIT_OK",
    "EXIT_BAD_INPUT",
    "EXIT_NO_PAIRS",
    "CrosscheckError",
    "read_imagej_csv",
    "resolve_recipe",
    "pair_objects",
    "compare_items",
    "rank_pairs",
    "main",
]

EXIT_OK = 0
EXIT_BAD_INPUT = 3
EXIT_NO_PAIRS = 4

DEFAULT_OUT = os.path.join(ROOT, "results")
FOLDER_PREFIX = "ImageJ대조_"
CROP_COUNT = 5                 # 차이 큰 짝·짝 없는 물체 그림의 수(각각)
CROP_MIN_SIDE = 240            # 자른 그림이 이보다 작으면 정수 배로 키웁니다(픽셀을 그대로 늘림)
CROP_MAX_ZOOM = 8
PAIR_MIN_DIST_PX = 2.0         # 짝 거리 상한의 하한(px)
EXTENT_TOL = 1.01              # ImageJ 무게중심이 사진 범위 안인지 볼 때의 여유(1 %)

# 견주는 항목(ImageJ Results 의 열 이름. docs/PROMPTS.md Phase 9 의 목록 순서, 이어서 경계 상자).
ITEMS = (
    "Area", "Perim.", "Major", "Minor", "Angle", "Circ.", "Feret", "FeretX", "FeretY", "FeretAngle",
    "MinFeret", "AR", "Round", "Solidity", "X", "Y", "BX", "BY", "Width", "Height",
)
ITEM_NAMES = {
    "Area": "면적", "Perim.": "둘레", "Major": "장축(타원)", "Minor": "단축(타원)", "Angle": "각도(타원)",
    "Circ.": "원형도", "Feret": "최대 지름(Feret)", "FeretX": "Feret 시작점 x", "FeretY": "Feret 시작점 y",
    "FeretAngle": "Feret 각도", "MinFeret": "최소 지름(MinFeret)", "AR": "장폭비(타원)", "Round": "둥글기",
    "Solidity": "충실도", "X": "무게중심 x", "Y": "무게중심 y", "BX": "경계 상자 x", "BY": "경계 상자 y",
    "Width": "경계 상자 폭", "Height": "경계 상자 높이",
}
_KIND = {
    "Area": "area", "Perim.": "length", "Major": "length", "Minor": "length", "Feret": "length",
    "MinFeret": "length", "X": "length", "Y": "length", "BX": "length", "BY": "length", "Width": "length",
    "Height": "length", "FeretX": "px", "FeretY": "px", "Angle": "angle", "FeretAngle": "angle",
    "Circ.": "ratio", "AR": "ratio", "Round": "ratio", "Solidity": "ratio",
}
# '차이가 큰 물체'를 고를 때 보는 항목(상대 차이 |우리 − ImageJ| / |ImageJ| 의 최댓값). 위치·각도는 빼고 봅니다.
SCORE_ITEMS = ("Area", "Perim.", "Major", "Minor", "Feret", "MinFeret", "Circ.", "AR", "Round", "Solidity")
# 짝짓기에 쓰는 무게중심 열(앞의 것이 있으면 그것을 씀)
PAIR_KEYS = (("X", "Y"), ("XM", "YM"))
# 이 프로그램에 없어 견주지 않는 ImageJ 열 가운데 알려 줄 것
KNOWN_NOT_COMPARED = {
    "XM": "질량 중심(밝기 가중). 이 프로그램은 재지 않습니다",
    "YM": "질량 중심(밝기 가중). 이 프로그램은 재지 않습니다",
}

TEXT = {
    "bad_args_advice": "python tools/imagej_crosscheck.py --help 로 쓰는 법을 보십시오.",
    "dpi_and_mm": "--dpi 와 --mm-per-px 는 함께 쓰지 않습니다.",
    "bad_number": "%s 는 0보다 큰 수여야 합니다. 받은 값: %s",
    "bad_set": "--set 은 '<이름>=<값>' 꼴이어야 하고 이름은 %s 가운데 하나여야 합니다. 받은 값: %s",
    "bad_set_value": "--set %s 의 값을 읽지 못했습니다: %s",
    "no_photo": "사진을 읽지 못했습니다: %s",
    "no_photo_advice": "ImageJ 로 잰 것과 같은 사진 파일 경로를 주십시오.",
    "no_csv": "ImageJ 결과 CSV 를 읽지 못했습니다: %s",
    "no_csv_advice": "ImageJ Results 창에서 File > Save As 로 저장한 파일을 주십시오.",
    "csv_no_header": "ImageJ 결과 CSV 에 열 이름 줄이 없습니다: %s",
    "csv_no_center": "ImageJ 결과 CSV 에 무게중심 열(X·Y 또는 XM·YM)이 없습니다.",
    "csv_no_center_advice": "ImageJ 의 Analyze > Set Measurements 에서 Centroid 를 켜고 다시 재 주십시오.",
    "csv_not_number": "ImageJ 결과 CSV %d 번째 줄의 %s 값이 수가 아닙니다: %s",
    "outside": "ImageJ 결과의 무게중심 %d 개가 사진 밖에 있습니다(사진 %d × %d px, 축척 %s).",
    "outside_advice": "같은 사진의 결과인지, 축척(--dpi·--mm-per-px)이 ImageJ 의 Set Scale 과 같은지 확인하십시오.",
    "unknown_recipe": "레시피 '%s'를 찾지 못했습니다.",
    "unknown_recipe_advice": "쓸 수 있는 레시피: %s 또는 내 레시피 .json 파일 경로를 주십시오.",
    "bad_recipe": "레시피를 읽지 못했습니다: %s",
    "needs_samples": "'%s' 레시피는 표본색이 있어야 분석할 수 있습니다.",
    "needs_samples_advice": "화면에서 표본색을 찍고 [레시피로 저장]한 뒤 그 .json 파일을 --recipe 로 주십시오.",
    "threshold_samples": "--threshold 는 자동 임계값 레시피에서만 씁니다.",
    "bad_threshold": "--threshold 는 otsu, triangle 이나 수여야 합니다. 받은 값: %s",
    "bad_settings": "분석 설정이 맞지 않습니다: %s",
    "bad_out": "결과 상위 폴더를 만들지 못했습니다: %s",
    "no_pairs": "짝을 지은 물체가 없습니다(이 프로그램 %d 개, ImageJ %d 개).",
    "no_pairs_advice": "같은 사진인지, 축척이 ImageJ 와 같은지, --max-dist 가 너무 작지 않은지 확인하십시오.",
    "done": "짝 %d 개(이 프로그램 %d 개, ImageJ %d 개, 이 프로그램에만 %d 개, ImageJ 에만 %d 개).",
    "folder": "결과 폴더: %s",
}


class CrosscheckError(Exception):
    """멈추고 종료 코드를 돌려줄 때(글 두 줄: 무엇이 그런지, 어떻게 하면 되는지)."""

    def __init__(self, code, message, advice=""):
        super().__init__(message)
        self.code = code
        self.message = message
        self.advice = advice


def _say(text):
    """콘솔에 한 줄 씁니다. 콘솔 인코딩(cp949 등)에 없는 글자는 '?' 로 바꿉니다."""
    try:
        print(text)
    except UnicodeEncodeError:
        enc = getattr(sys.stdout, "encoding", None) or "ascii"
        print(text.encode(enc, errors="replace").decode(enc, errors="replace"))


# ---------------------------------------------------------------------------
# ImageJ 결과 CSV
# ---------------------------------------------------------------------------

def _decode(raw):
    for enc in ("utf-8-sig", "cp949"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1")


def read_imagej_csv(path):
    """ImageJ Results 표 파일을 읽습니다.

    돌려주는 값: {'columns': 열 이름 목록(맨 앞 번호 열 제외), 'rows': [{'row': ImageJ 행 번호(1부터), 열: 값}, ...],
                 'center': ('X', 'Y') 또는 ('XM', 'YM')}
    - 쉼표(.csv)와 탭(.xls·.txt) 모두 받습니다. 첫 줄의 구분자 수로 고릅니다.
    - 맨 앞 열 이름이 비어 있으면(ImageJ 의 'Save row numbers') 그 값을 행 번호로 씁니다. 아니면 1, 2, 3, ...
    - ITEMS 와 무게중심 열의 값은 수여야 합니다('NaN' 은 받음). 그 밖의 열(Label 등)은 글 그대로 둡니다.
    예외: CrosscheckError(EXIT_BAD_INPUT).
    """
    try:
        with open(path, "rb") as f:
            raw = f.read()
    except OSError as e:
        raise CrosscheckError(EXIT_BAD_INPUT, TEXT["no_csv"] % path, TEXT["no_csv_advice"]) from e
    lines = [ln for ln in _decode(raw).splitlines() if ln.strip()]
    if not lines:
        raise CrosscheckError(EXIT_BAD_INPUT, TEXT["csv_no_header"] % path, TEXT["no_csv_advice"])
    delim = "\t" if lines[0].count("\t") > lines[0].count(",") else ","
    records = list(csv.reader(lines, delimiter=delim))
    header = [h.strip() for h in records[0]]
    has_index = bool(header) and header[0] == ""
    columns = header[1:] if has_index else header
    numeric = set(ITEMS) | {k for pair in PAIR_KEYS for k in pair}
    rows = []
    for n, rec in enumerate(records[1:], start=1):
        cells = [c.strip() for c in rec]
        if has_index:
            try:
                row_no = int(float(cells[0]))
            except (ValueError, IndexError):
                row_no = n
            cells = cells[1:]
        else:
            row_no = n
        row = {"row": row_no}
        for name, cell in zip(columns, cells):
            if name in numeric:
                try:
                    row[name] = float(cell)
                except ValueError:
                    raise CrosscheckError(EXIT_BAD_INPUT, TEXT["csv_not_number"] % (n + 1, name, cell),
                                          TEXT["no_csv_advice"]) from None
            else:
                row[name] = cell
        rows.append(row)
    center = None
    for pair in PAIR_KEYS:
        if pair[0] in columns and pair[1] in columns:
            center = pair
            break
    if center is None:
        raise CrosscheckError(EXIT_BAD_INPUT, TEXT["csv_no_center"], TEXT["csv_no_center_advice"])
    return {"columns": columns, "rows": rows, "center": center}


# ---------------------------------------------------------------------------
# 레시피와 분석 인자
# ---------------------------------------------------------------------------

def _builtin_recipes():
    out = []
    names = list_recipes()
    for rid in BUILTIN_ORDER:
        if rid in names:
            out.append(load_recipe(rid))
    for rid in PART_RECIPE_ORDER:
        out.append(load_part_recipe(rid))
    return out


def resolve_recipe(arg):
    """--recipe 의 값(.json 경로 → id → 화면 이름 순서로 찾음)을 레시피 dict 로 바꿉니다.
    예외: CrosscheckError(EXIT_BAD_INPUT)."""
    try:
        if arg.lower().endswith(".json") and os.path.isfile(arg):
            return load_recipe(os.path.abspath(arg))
        builtins = _builtin_recipes()
    except RecipeError as e:
        raise CrosscheckError(EXIT_BAD_INPUT, TEXT["bad_recipe"] % e, TEXT["bad_args_advice"]) from None
    for r in builtins:
        if arg == r["id"] or arg == r.get("name"):
            return r
    listed = ", ".join("%s(%s)" % (r["id"], r.get("name", "")) for r in builtins)
    raise CrosscheckError(EXIT_BAD_INPUT, TEXT["unknown_recipe"] % arg, TEXT["unknown_recipe_advice"] % listed)


def _parse_setting(text):
    if "=" not in text:
        raise CrosscheckError(EXIT_BAD_INPUT, TEXT["bad_set"] % (", ".join(SETTING_KEYS), text),
                              TEXT["bad_args_advice"])
    key, value = (s.strip() for s in text.split("=", 1))
    if key not in SETTING_KEYS:
        raise CrosscheckError(EXIT_BAD_INPUT, TEXT["bad_set"] % (", ".join(SETTING_KEYS), text),
                              TEXT["bad_args_advice"])
    low = value.lower()
    try:
        if key in ("split", "fill", "exclude_edges"):
            if low in ("1", "true", "on", "yes", "켬"):
                return key, True
            if low in ("0", "false", "off", "no", "끔"):
                return key, False
            raise ValueError(value)
        if key in ("min_area_px", "min_area_mm2"):
            return key, (None if low in ("none", "null", "") else float(value))
        if key == "thin_iterations":
            return key, int(value)
        return key, value
    except ValueError:
        raise CrosscheckError(EXIT_BAD_INPUT, TEXT["bad_set_value"] % (key, value), TEXT["bad_args_advice"]) from None


def analysis_arguments(recipe, threshold=None, set_values=()):
    """레시피와 명령줄 값으로 analyze_image 의 인자 dict 를 만듭니다(화면 세션과 같은 규칙).
    표본색 레시피: 범주마다 찍어 둔 표본(points 의 rgb)을 씁니다. 표본이 없는 범주가 있으면 CrosscheckError."""
    settings = dict(recipe.get("settings") or {})
    for item in set_values:
        key, value = _parse_setting(item)
        settings[key] = value
    args = {"recipe": recipe["engine_recipe"], "settings": settings}
    seg = recipe.get("segmentation") or {}
    if seg.get("kind") == "samples":
        if threshold is not None:
            raise CrosscheckError(EXIT_BAD_INPUT, TEXT["threshold_samples"], TEXT["bad_args_advice"])
        cats = recipe.get("categories") or []
        if not cats or any(not c.get("points") for c in cats):
            raise CrosscheckError(EXIT_BAD_INPUT, TEXT["needs_samples"] % recipe.get("name", recipe["id"]),
                                  TEXT["needs_samples_advice"])
        args["samples"] = {c["name"]: [tuple(int(v) for v in p["rgb"]) for p in c["points"]] for c in cats}
        args["background"] = [c["name"] for c in cats if c.get("background")]
        args["with_color"] = False
        return args
    method = seg.get("default_method", "otsu")
    if threshold is None:
        args["auto"] = {"method": method}
        return args
    low = str(threshold).strip().lower()
    if low in ("otsu", "triangle"):
        args["auto"] = {"method": low}
        return args
    try:
        value = float(threshold)
    except ValueError:
        value = float("nan")
    if not math.isfinite(value):
        raise CrosscheckError(EXIT_BAD_INPUT, TEXT["bad_threshold"] % threshold, TEXT["bad_args_advice"])
    args["auto"] = {"method": "manual", "value": value}
    return args


# ---------------------------------------------------------------------------
# 짝짓기와 통계
# ---------------------------------------------------------------------------

def pair_objects(ours_xy, ij_xy, ours_limit):
    """무게중심 거리로 일대일 짝을 짓습니다.

    ours_xy, ij_xy : [(x, y), ...] (px)
    ours_limit     : 이 프로그램 물체마다 짝 거리 상한(px) 목록
    돌려주는 값: (짝 [(i, j, 거리)] — i, j 는 0 부터의 자리, 이 프로그램에만 있는 자리 목록, ImageJ 에만 있는 자리 목록)
    규칙: 상한 안의 후보를 (거리, i, j) 순서로 늘어놓고 앞에서부터 두 쪽 모두 짝이 없으면 짝으로 정합니다.
    """
    a = np.asarray(ours_xy, dtype=float).reshape(-1, 2)
    b = np.asarray(ij_xy, dtype=float).reshape(-1, 2)
    lim = np.asarray(ours_limit, dtype=float).reshape(-1)
    cands = []
    if len(a) and len(b):
        for i in range(len(a)):
            d = np.hypot(b[:, 0] - a[i, 0], b[:, 1] - a[i, 1])
            for j in np.nonzero(d <= lim[i])[0]:
                cands.append((float(d[j]), i, int(j)))
    cands.sort()
    used_a, used_b, pairs = set(), set(), []
    for d, i, j in cands:
        if i in used_a or j in used_b:
            continue
        used_a.add(i)
        used_b.add(j)
        pairs.append((i, j, d))
    pairs.sort(key=lambda p: (p[0], p[1]))
    return (pairs, [i for i in range(len(a)) if i not in used_a], [j for j in range(len(b)) if j not in used_b])


def _angle_near(ours, ij):
    """180도 주기 각도: ImageJ 값을 이 프로그램 값에 가장 가까운 쪽(ij + 180k)으로 옮긴 값."""
    return ij + 180.0 * round((ours - ij) / 180.0)


def _pair_values(item, ours_row, ij_row):
    """짝 하나의 (우리 값, ImageJ 값(각도는 옮긴 값)) 또는 None(어느 쪽이든 값이 없거나 NaN)."""
    a = ours_row.get(item)
    b = ij_row.get(item)
    if a is None or b is None:
        return None
    a, b = float(a), float(b)
    if not (math.isfinite(a) and math.isfinite(b)):
        return None
    if _KIND[item] == "angle":
        b = _angle_near(a, b)
    return a, b


def compare_items(pairs, ours_rows, ij_rows, items):
    """항목마다 통계 dict 의 목록. 키: item, n, mean_ours, mean_imagej, mean_diff, sd_diff, max_abs_diff, r.
    차이는 '이 프로그램 − ImageJ'. 표준편차는 n − 1 로 나눔(n < 2 이면 None). 상관계수는 n < 2 이거나 한쪽 값이
    모두 같으면 None."""
    out = []
    for item in items:
        a, b = [], []
        for i, j, _d in pairs:
            v = _pair_values(item, ours_rows[i], ij_rows[j])
            if v is not None:
                a.append(v[0])
                b.append(v[1])
        n = len(a)
        st = {"item": item, "n": n, "mean_ours": None, "mean_imagej": None, "mean_diff": None, "sd_diff": None,
              "max_abs_diff": None, "r": None}
        if n:
            av, bv = np.array(a), np.array(b)
            diff = av - bv
            st["mean_ours"] = float(av.mean())
            st["mean_imagej"] = float(bv.mean())
            st["mean_diff"] = float(diff.mean())
            st["max_abs_diff"] = float(np.abs(diff).max())
            if n >= 2:
                st["sd_diff"] = float(diff.std(ddof=1))
                if np.ptp(av) > 0 and np.ptp(bv) > 0:
                    st["r"] = float(np.corrcoef(av, bv)[0, 1])
        out.append(st)
    return out


def _score(ours_row, ij_row, items):
    """짝 하나의 '가장 큰 상대 차이'와 그 항목. 견줄 항목이 없으면 (0.0, None)."""
    best, which = 0.0, None
    for item in items:
        v = _pair_values(item, ours_row, ij_row)
        if v is None:
            continue
        a, b = v
        if a == b:
            rel = 0.0
        elif b == 0.0:
            rel = math.inf
        else:
            rel = abs(a - b) / abs(b)
        if which is None or rel > best:
            best, which = rel, item
    return best, which


def rank_pairs(pairs, ours_rows, ij_rows, items, count=CROP_COUNT):
    """상대 차이가 큰 짝 count 개: [(자리 k, 점수, 항목)]. 같으면 이 프로그램 번호 순서."""
    scored = []
    for k, (i, j, _d) in enumerate(pairs):
        s, which = _score(ours_rows[i], ij_rows[j], items)
        scored.append((-s, int(ours_rows[i]["Label"]), k, s, which))
    scored.sort()
    return [(k, s, which) for _neg, _lab, k, s, which in scored[:count]]


# ---------------------------------------------------------------------------
# 자른 그림
# ---------------------------------------------------------------------------

def _box_px(row, scale):
    """행의 경계 상자(BX, BY, Width, Height)를 px 로. 없으면 None."""
    if not all(k in row and row[k] is not None for k in ("BX", "BY", "Width", "Height")):
        return None
    vals = [float(row[k]) / scale for k in ("BX", "BY", "Width", "Height")]
    if not all(math.isfinite(v) for v in vals):
        return None
    return vals


def _crop_window(boxes, centers, shape):
    """그림을 자를 자리 (x0, y0, x1, y1): 상자들과 점들을 모두 덮고 둘레에 여백을 둡니다."""
    h, w = shape
    xs, ys = [], []
    for b in boxes:
        if b is not None:
            xs += [b[0], b[0] + b[2]]
            ys += [b[1], b[1] + b[3]]
    for c in centers:
        if c is not None:
            xs.append(c[0])
            ys.append(c[1])
    if not xs:
        return 0, 0, w, h
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    side = max(x1 - x0, y1 - y0, 16.0)
    pad = max(10.0, 0.3 * side)
    return (max(0, int(math.floor(x0 - pad))), max(0, int(math.floor(y0 - pad))),
            min(w, int(math.ceil(x1 + pad))), min(h, int(math.ceil(y1 + pad))))


def _draw_cross(img, x, y):
    """ImageJ 무게중심 표시: 흰 '+'(2 px)와 그 바깥 검은 선(1 px). DESIGN 2.4 의 흰·검 2중선이고 새 색을 쓰지 않습니다.
    윤곽선이 이 표시 위에 오도록 draw_qa 보다 먼저 그립니다. 알약(번호 등) 바탕은 반투명이라 그 자리에 그린 '+' 가 비쳐
    글자를 가리므로, _crop_figure 가 알약 자리를 지웁니다(재수정 V2-02)."""
    import cv2
    side = max(img.shape[0], img.shape[1])
    arm = max(6, int(round(0.05 * side)))
    cx, cy = int(round(x)), int(round(y))
    dark = tuple(int(v) for v in _colors.PHOTO_OUTLINE_OUTER)
    light = tuple(int(v) for v in _colors.PHOTO_OUTLINE)
    white = _colors.PHOTO_OUTLINE_PX
    outer = _colors.PHOTO_OUTLINE_OUTER_PX
    for color, width, extra in ((dark, white + 2 * outer, outer), (light, white, 0)):
        cv2.line(img, (cx - arm - extra, cy), (cx + arm + extra, cy), color, width)
        cv2.line(img, (cx, cy - arm - extra), (cx, cy + arm + extra), color, width)


def _crop_figure(rgb, labels, res, window, ij_centers):
    """잘라서 키운 뒤 ImageJ 무게중심 '+' 를 그리고, 그 위에 QA 그림과 같은 표시(윤곽·번호·뺀 물체 점선)를 그립니다.

    재수정 V2-02(독립 검증): 짝이 맞으면 두 무게중심이 거의 같아 '+' 가 번호 알약 자리를 지납니다. 알약 바탕은 반투명이라
    '+' 가 비쳐 번호를 가렸습니다. 그래서 '+' 가 있으면 draw_qa 를 한 번 먼저 불러 알약 자리(info['pills'])를 얻고, 그
    자리는 '+' 를 지운(자른 사진 그대로의) 영상에 다시 draw_qa 를 부릅니다. 알약 자리는 사진 픽셀이 아니라 라벨·글로만
    정해지므로 두 번 모두 같습니다. '+' 가 없으면 예전처럼 한 번만 부릅니다."""
    x0, y0, x1, y1 = window
    sub_rgb = rgb[y0:y1, x0:x1]
    sub_lab = labels[y0:y1, x0:x1]
    side = max(sub_rgb.shape[0], sub_rgb.shape[1], 1)
    zoom = int(min(CROP_MAX_ZOOM, max(1, math.ceil(CROP_MIN_SIDE / side))))
    if zoom > 1:
        sub_rgb = np.repeat(np.repeat(sub_rgb, zoom, axis=0), zoom, axis=1)
        sub_lab = np.repeat(np.repeat(sub_lab, zoom, axis=0), zoom, axis=1)
    sub_lab = np.ascontiguousarray(sub_lab)
    sub_rgb = np.array(sub_rgb, dtype=np.uint8, copy=True, order="C")
    excluded = []
    for e in res.get("excluded") or []:
        bx, by, bw, bh = e["bbox"]
        if bx + bw <= x0 or by + bh <= y0 or bx >= x1 or by >= y1:
            continue
        excluded.append({"reason": e["reason"], "bbox": [(bx - x0) * zoom, (by - y0) * zoom, bw * zoom, bh * zoom]})
    centers = [c for c in ij_centers if c is not None]
    if not centers:
        return draw_qa(sub_rgb, sub_lab, numbers=True, flags=res.get("objects"), excluded=excluded or None)
    info = {}
    draw_qa(sub_rgb, sub_lab, numbers=True, flags=res.get("objects"), excluded=excluded or None, info=info)
    crossed = sub_rgb.copy()
    for c in centers:
        _draw_cross(crossed, (c[0] - x0) * zoom, (c[1] - y0) * zoom)
    for _text, rect, _kind in info.get("pills") or ():
        px, py, pw, ph = (int(v) for v in rect[:4])
        crossed[max(0, py):py + ph, max(0, px):px + pw] = sub_rgb[max(0, py):py + ph, max(0, px):px + pw]
    return draw_qa(crossed, sub_lab, numbers=True, flags=res.get("objects"), excluded=excluded or None)


# ---------------------------------------------------------------------------
# 파일 쓰기
# ---------------------------------------------------------------------------

def _num(v):
    """CSV 칸: 수는 되돌려 읽으면 같은 값이 되는 가장 짧은 글(repr), 없으면 빈칸."""
    if v is None:
        return ""
    if isinstance(v, (int, np.integer)) and not isinstance(v, bool):
        return str(int(v))
    v = float(v)
    if not math.isfinite(v):
        return ""
    return repr(v)


def _short(v):
    """md 표 칸: 유효숫자 6자리."""
    if v is None:
        return "—"
    v = float(v)
    if not math.isfinite(v):
        return "—"
    return "%.6g" % v


def _write_csv(path, header, rows):
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\r\n")
    w.writerow(header)
    for r in rows:
        w.writerow(r)
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        f.write(buf.getvalue())


def _unit(item, unit):
    kind = _KIND[item]
    if kind == "area":
        return unit + "2"
    if kind == "length":
        return unit
    if kind == "px":
        return "px"
    if kind == "angle":
        return "도"
    return ""


ITEM_CSV_HEADER = ["항목", "이름", "단위", "짝 수", "이 프로그램 평균", "ImageJ 평균", "평균 차이(이 프로그램 - ImageJ)",
                   "차이 표준편차", "최대 절대 차이", "상관계수"]


def _item_csv_rows(stats, unit):
    return [[s["item"], ITEM_NAMES[s["item"]], _unit(s["item"], unit), s["n"], _num(s["mean_ours"]),
             _num(s["mean_imagej"]), _num(s["mean_diff"]), _num(s["sd_diff"]), _num(s["max_abs_diff"]), _num(s["r"])]
            for s in stats]


def _pair_csv(path, pairs, only_ours, only_ij, ours_rows, ij_rows, items, score_items):
    header = ["상태", "이 프로그램 번호", "ImageJ 행", "거리_px", "최대 상대 차이", "최대 상대 차이 항목"]
    for item in items:
        header += [item + "_이 프로그램", item + "_ImageJ", item + "_차이"]
    rows = []
    for i, j, d in pairs:
        s, which = _score(ours_rows[i], ij_rows[j], score_items)
        line = ["짝", int(ours_rows[i]["Label"]), ij_rows[j]["row"], _num(d), _num(s), which or ""]
        for item in items:
            v = _pair_values(item, ours_rows[i], ij_rows[j])
            if v is None:
                line += [_num(ours_rows[i].get(item)), _num(ij_rows[j].get(item)), ""]
            else:
                line += [_num(v[0]), _num(ij_rows[j].get(item)), _num(v[0] - v[1])]
        rows.append(line)
    for i in only_ours:
        rows.append(["이 프로그램에만", int(ours_rows[i]["Label"]), "", "", "", ""]
                    + sum(([_num(ours_rows[i].get(item)), "", ""] for item in items), []))
    for j in only_ij:
        rows.append(["ImageJ 에만", "", ij_rows[j]["row"], "", "", ""]
                    + sum((["", _num(ij_rows[j].get(item)), ""] for item in items), []))
    _write_csv(path, header, rows)


def _on_off(v):
    return "켬" if v else "끔"


def _settings_line(obj):
    used = obj.get("min_area_used") or {}
    if used.get("value") in (None, 0, 0.0):
        min_area = "끔"
    elif used.get("unit") == "mm2":
        min_area = "%s mm²(= %s px)" % (_short(used["value"]), _short(used.get("px_equivalent")))
    else:
        min_area = "%s px" % _short(used.get("value"))
    thin = obj.get("thin_iterations") or 0
    thin_text = "끔" if not thin else "세기 %d·%s" % (thin, "원형" if obj.get("thin_kernel") == "disk" else "정사각형")
    return ("붙은 물체 분리 %s(ImageJ Watershed), 구멍 메우기 %s(ImageJ Include holes), 가장자리 물체 제외 %s"
            "(ImageJ Exclude on edges), 최소 면적 %s(ImageJ Size), 까락·지경 제거 %s"
            % (_on_off(obj.get("split")), _on_off(obj.get("fill")), _on_off(obj.get("exclude_edges")), min_area,
               thin_text))


def _segmentation_line(cond):
    seg = cond.get("segmentation") or {}
    result = seg.get("result")
    if isinstance(result, dict):
        method = {"otsu": "Otsu", "triangle": "Triangle", "manual": "수동 값"}.get(result.get("method"),
                                                                                  str(result.get("method")))
        return "자동 임계값 %s, 배경과의 색 차이 임계값 %s(밝기 0~255 의 임계값과 다름)" % (
            method, _short(result.get("threshold")))
    names = seg.get("category_names") or []
    return "표본색 분류(범주: %s)" % ", ".join(str(n) for n in names)


def _md_table(header, rows):
    lines = ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|"]
    for r in rows:
        lines.append("| " + " | ".join(str(c) for c in r) + " |")
    return lines


def _write_md(path, info):
    L = ["# ImageJ 대조 결과", ""]
    L += ["- 사진: %s(%d × %d px)" % (info["photo_name"], info["width"], info["height"]),
          "- ImageJ 결과: %s(행 %d 개)" % (info["csv_name"], info["n_imagej"]),
          "- 레시피: %s(%s), 엔진 레시피 '%s'" % (info["recipe_name"], info["recipe_id"], info["engine_recipe"]),
          "- 물체 분리: %s" % info["segmentation"],
          "- 설정: %s" % info["settings"],
          "- 축척: %s" % info["scale_text"],
          "- 짝 거리 상한: %s" % info["limit_text"],
          "- 짝짓기에 쓴 ImageJ 열: %s, %s" % info["center"],
          "- 프로그램 판 %s, 만든 때 %s" % (__version__, info["made_at"]), ""]
    L += ["## 짝", ""]
    L += _md_table(["구분", "수"], [["이 프로그램 물체", info["n_ours"]], ["ImageJ 물체", info["n_imagej"]],
                                   ["짝", info["n_pairs"]], ["이 프로그램에만", info["n_only_ours"]],
                                   ["ImageJ 에만", info["n_only_imagej"]]])
    L += ["", "## 항목별 차이(이 프로그램 − ImageJ)", ""]
    rows = []
    for s in info["stats"]:
        rows.append([s["item"], ITEM_NAMES[s["item"]], _unit(s["item"], info["unit"]) or "—", s["n"],
                     _short(s["mean_ours"]), _short(s["mean_imagej"]), _short(s["mean_diff"]), _short(s["sd_diff"]),
                     _short(s["max_abs_diff"]), _short(s["r"])])
    L += _md_table(["항목", "이름", "단위", "짝 수", "이 프로그램 평균", "ImageJ 평균", "평균 차이", "차이 표준편차",
                    "최대 절대 차이", "상관계수"], rows)
    L += ["", "- 같은 값은 항목별_차이.csv 에 전체 자릿수로 있습니다. 짝마다의 값은 짝_목록.csv 에 있습니다.",
          "- 각도(Angle, FeretAngle)는 180도 주기라 ImageJ 값을 이 프로그램 값에 가장 가까운 쪽(±180도)으로 옮겨 셉니다.",
          "- FeretX, FeretY 는 ImageJ 처럼 축척과 상관없이 px 입니다.",
          "- 상관계수는 짝이 2개 미만이거나 한쪽 값이 모두 같으면 비워 둡니다(—)."]
    if info["not_compared"]:
        L.append("- 견주지 않은 ImageJ 열: " + ", ".join(
            "%s(%s)" % (c, KNOWN_NOT_COMPARED[c]) if c in KNOWN_NOT_COMPARED else c for c in info["not_compared"]))
    L += ["", "## 차이가 큰 짝", "",
          "짝마다 %s 가운데 상대 차이(|이 프로그램 − ImageJ| ÷ |ImageJ|)가 가장 큰 값으로 줄을 세웠습니다."
          % ", ".join(info["score_items"]) if info["score_items"] else "상대 차이를 셀 항목이 없어 번호 순서입니다.", ""]
    if info["worst"] and all(w["score"] == 0 for w in info["worst"]):
        L += ["모든 짝의 상대 차이가 0 입니다. 아래는 번호 순서로 보인 것입니다.", ""]
    if info["worst"]:
        L += _md_table(["순위", "이 프로그램 번호", "ImageJ 행", "거리(px)", "가장 큰 상대 차이", "항목", "그림"],
                       [[w["rank"], w["label"], w["row"], _short(w["distance_px"]), _short(w["score"]),
                         w["item"] or "—", w["file"]] for w in info["worst"]])
    else:
        L.append("짝이 없습니다.")
    L += ["", "## 짝이 없는 물체", ""]
    for title, key, idname in (("이 프로그램에만", "only_ours", "이 프로그램 번호"), ("ImageJ 에만", "only_imagej", "ImageJ 행")):
        L.append("### %s(%d 개)" % (title, len(info[key])))
        L.append("")
        if info[key]:
            L += _md_table([idname, "면적(%s)" % _unit("Area", info["unit"]), "무게중심 x(px)", "무게중심 y(px)", "그림"],
                           [[o["id"], _short(o["area"]), _short(o["x_px"]), _short(o["y_px"]), o["file"] or ""]
                            for o in info[key]])
            if len(info[key]) > CROP_COUNT:
                L.append("")
                L.append("그림은 면적이 큰 것부터 %d 개만 만들었습니다." % CROP_COUNT)
        else:
            L.append("없습니다.")
        L.append("")
    L += ["## 그림 읽는 법", "",
          "- 그림/ 폴더의 그림은 물체 둘레를 잘라 정수 배로 키운 것입니다(픽셀을 그대로 늘림).",
          "- 흰·검 윤곽과 번호: 이 프로그램이 찾은 물체입니다(결과 폴더의 QA 그림과 같은 표시). 번호 옆 '!' 는 주의 물체"
          "(분리로 생김·테두리), '?' 는 분리 의심입니다.",
          "- 점선 상자와 '테두리'·'작음': 이 프로그램이 뺀 물체입니다(가장자리 물체 제외, 최소 면적).",
          "- 흰·검 '+': ImageJ 결과의 무게중심입니다(그림 안에 든 것 모두).", ""]
    if info["warnings"]:
        L += ["## 이 프로그램의 주의·알림", ""]
        L += ["- %s(%s)" % (w["message"], w["code"]) for w in info["warnings"]]
        L.append("")
    L += ["## 차이를 볼 때", "",
          "- 계산식은 ImageJ 1.54p 와 같습니다. 같은 물체 픽셀이면 값이 같습니다.",
          "- 차이는 대개 물체 픽셀을 고르는 방식에서 옵니다. 이 프로그램의 자동 임계값은 밝기가 아니라 배경과의 색 차이로 "
          "나눕니다. 그래서 경계 픽셀이 조금 다를 수 있습니다.",
          "- 짝이 없는 물체는 대개 설정 차이입니다. ImageJ 의 Include holes·Exclude on edges·Size·Watershed 가 위 '설정'과 "
          "같은지 보십시오.",
          "- 값을 맞추려고 이 프로그램의 계산식이나 임계값을 바꾸지 않습니다. 이 표는 차이를 보고만 합니다.", ""]
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(L))


# ---------------------------------------------------------------------------
# 명령줄
# ---------------------------------------------------------------------------

class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise CrosscheckError(EXIT_BAD_INPUT, message, TEXT["bad_args_advice"])


def _parse(argv):
    p = _Parser(prog="python tools/imagej_crosscheck.py",
                description="ImageJ Analyze Particles 결과와 이 프로그램의 결과를 물체마다 짝지어 견줍니다.")
    p.add_argument("photo", help="ImageJ 로 잰 것과 같은 사진 파일(읽기만 함)")
    p.add_argument("csv", help="ImageJ Results 창을 저장한 파일(.csv·.xls·.txt)")
    p.add_argument("--recipe", required=True, help="레시피 id, 레시피 이름 또는 내 레시피 .json 경로")
    p.add_argument("--dpi", default=None, help="해상도(dpi). ImageJ Set Scale 과 같게(mm)")
    p.add_argument("--mm-per-px", default=None, help="축척(mm/px). ImageJ Set Scale 과 같게")
    p.add_argument("--threshold", default=None, help="자동 임계값 방법 otsu·triangle 또는 수동 값")
    p.add_argument("--set", action="append", default=[], help="설정 덮어쓰기 <이름>=<값>(여러 번)")
    p.add_argument("--max-dist", default=None, help="짝 거리 상한(px)")
    p.add_argument("--out", default=None, help="결과 폴더를 만들 상위 폴더(기본: 저장소의 results)")
    return p.parse_args(argv)


def _positive(text, name):
    try:
        v = float(text)
    except (TypeError, ValueError):
        v = float("nan")
    if not (math.isfinite(v) and v > 0):
        raise CrosscheckError(EXIT_BAD_INPUT, TEXT["bad_number"] % (name, text), TEXT["bad_args_advice"])
    return v


def _finite(v):
    return v is not None and math.isfinite(float(v))


def _run(argv):
    args = _parse(argv)
    if args.dpi is not None and args.mm_per_px is not None:
        raise CrosscheckError(EXIT_BAD_INPUT, TEXT["dpi_and_mm"], TEXT["bad_args_advice"])
    scale = None
    scale_text = "없음(px 단위. ImageJ 결과도 px 여야 합니다)"
    if args.dpi is not None:
        dpi = _positive(args.dpi, "--dpi")
        scale = 25.4 / dpi
        scale_text = "--dpi %s(%s mm/px)" % (args.dpi, _short(scale))
    elif args.mm_per_px is not None:
        scale = _positive(args.mm_per_px, "--mm-per-px")
        scale_text = "--mm-per-px %s" % args.mm_per_px
    max_dist = _positive(args.max_dist, "--max-dist") if args.max_dist is not None else None
    photo = os.path.abspath(args.photo)
    try:
        rgb = read_image(photo)
    except (ImageNotFoundError, ImageReadError, OSError, ValueError) as e:
        raise CrosscheckError(EXIT_BAD_INPUT, TEXT["no_photo"] % e, TEXT["no_photo_advice"]) from None
    ij = read_imagej_csv(args.csv)
    recipe = resolve_recipe(args.recipe)
    akw = analysis_arguments(recipe, args.threshold, args.set)
    u = scale if scale is not None else 1.0
    unit = "mm" if scale is not None else "px"
    height, width = rgb.shape[:2]
    cx, cy = ij["center"]
    ij_rows = ij["rows"]
    ij_xy = [(r[cx] / u, r[cy] / u) for r in ij_rows]
    outside = sum(1 for x, y in ij_xy
                  if not (_finite(x) and _finite(y) and -0.5 <= x <= width * EXTENT_TOL
                          and -0.5 <= y <= height * EXTENT_TOL))
    if outside:
        raise CrosscheckError(EXIT_BAD_INPUT, TEXT["outside"] % (outside, width, height, scale_text),
                              TEXT["outside_advice"])
    out_root = os.path.abspath(args.out or DEFAULT_OUT)
    relation = source_out_relation(os.path.dirname(photo), out_root)
    if relation in OUT_IN_SOURCE_TEXT:
        raise CrosscheckError(EXIT_BAD_INPUT, OUT_IN_SOURCE_TEXT[relation], OUT_IN_SOURCE_ADVICE)

    try:
        res = analyze_image(rgb, mm_per_px=scale, **akw)
    except ValueError as e:
        raise CrosscheckError(EXIT_BAD_INPUT, TEXT["bad_settings"] % e, TEXT["bad_args_advice"]) from None
    ours_rows = res["rows"]
    labels = res["labels"]
    ours_xy = [(r["X"] / u, r["Y"] / u) for r in ours_rows]
    if max_dist is not None:
        limits = [max_dist] * len(ours_rows)
        limit_text = "--max-dist %s px" % args.max_dist
    else:
        limits = [max(PAIR_MIN_DIST_PX, 0.5 * r["MinFeret"] / u) if _finite(r.get("MinFeret")) else PAIR_MIN_DIST_PX
                  for r in ours_rows]
        limit_text = "물체마다 max(%s px, 이 프로그램 MinFeret 의 절반)" % _short(PAIR_MIN_DIST_PX)
    pairs, only_ours, only_ij = pair_objects(ours_xy, ij_xy, limits)
    items = [it for it in ITEMS if it in ij["columns"]]
    score_items = [it for it in SCORE_ITEMS if it in items]
    stats = compare_items(pairs, ours_rows, ij_rows, items)
    worst = rank_pairs(pairs, ours_rows, ij_rows, score_items)
    not_compared = [c for c in ij["columns"] if c not in ITEMS and c not in ("X", "Y")]

    try:
        folder, folder_name = make_export_folder(out_root, FOLDER_PREFIX + os.path.splitext(os.path.basename(photo))[0])
        fig_dir = os.path.join(folder, "그림")
        os.makedirs(fig_dir, exist_ok=True)
    except (OSError, ValueError) as e:
        raise CrosscheckError(EXIT_BAD_INPUT, TEXT["bad_out"] % e, TEXT["bad_args_advice"]) from None

    def centers_in(window):
        x0, y0, x1, y1 = window
        return [p for p in ij_xy if x0 <= p[0] <= x1 and y0 <= p[1] <= y1]

    def save(img, name):
        write_image(os.path.join(fig_dir, name), img)
        return "그림/" + name

    worst_info = []
    for rank, (k, score, which) in enumerate(worst, start=1):
        i, j, d = pairs[k]
        window = _crop_window([_box_px(ours_rows[i], u), _box_px(ij_rows[j], u)], [ours_xy[i], ij_xy[j]],
                              (height, width))
        name = "차이_%d위_이프로그램%d_ImageJ%d.png" % (rank, int(ours_rows[i]["Label"]), ij_rows[j]["row"])
        file = save(_crop_figure(rgb, labels, res, window, centers_in(window)), name)
        worst_info.append({"rank": rank, "label": int(ours_rows[i]["Label"]), "row": ij_rows[j]["row"],
                           "distance_px": d, "score": score, "item": which, "file": file})

    def area_key(row):
        a = row.get("Area")
        return -float(a) if _finite(a) else 0.0

    only_ours_info = []
    for n, i in enumerate(sorted(only_ours, key=lambda i: (area_key(ours_rows[i]), i))):
        r = ours_rows[i]
        entry = {"id": int(r["Label"]), "area": r.get("Area"), "x_px": ours_xy[i][0], "y_px": ours_xy[i][1],
                 "file": None}
        if n < CROP_COUNT:
            window = _crop_window([_box_px(r, u)], [ours_xy[i]], (height, width))
            entry["file"] = save(_crop_figure(rgb, labels, res, window, centers_in(window)),
                                 "이프로그램에만_%d_번호%d.png" % (n + 1, entry["id"]))
        only_ours_info.append(entry)
    only_ij_info = []
    for n, j in enumerate(sorted(only_ij, key=lambda j: (area_key(ij_rows[j]), j))):
        r = ij_rows[j]
        entry = {"id": r["row"], "area": r.get("Area"), "x_px": ij_xy[j][0], "y_px": ij_xy[j][1], "file": None}
        if n < CROP_COUNT:
            box = _box_px(r, u)
            if box is None:
                area_px = float(r["Area"]) / (u * u) if _finite(r.get("Area")) else 0.0
                half = max(16.0, math.sqrt(max(area_px, 0.0)))
                box = [ij_xy[j][0] - half, ij_xy[j][1] - half, 2 * half, 2 * half]
            window = _crop_window([box], [ij_xy[j]], (height, width))
            entry["file"] = save(_crop_figure(rgb, labels, res, window, centers_in(window)),
                                 "ImageJ에만_%d_행%d.png" % (n + 1, entry["id"]))
        only_ij_info.append(entry)

    _write_csv(os.path.join(folder, "항목별_차이.csv"), ITEM_CSV_HEADER, _item_csv_rows(stats, unit))
    _pair_csv(os.path.join(folder, "짝_목록.csv"), pairs, only_ours, only_ij, ours_rows, ij_rows, items, score_items)
    cond = res.get("conditions") or {}
    made_at = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    info = {
        "photo_name": os.path.basename(photo), "width": width, "height": height,
        "csv_name": os.path.basename(args.csv), "n_imagej": len(ij_rows), "n_ours": len(ours_rows),
        "n_pairs": len(pairs), "n_only_ours": len(only_ours), "n_only_imagej": len(only_ij),
        "recipe_name": recipe.get("name", ""), "recipe_id": recipe["id"], "engine_recipe": recipe["engine_recipe"],
        "segmentation": _segmentation_line(cond), "settings": _settings_line(cond.get("objects") or {}),
        "scale_text": scale_text, "limit_text": limit_text, "center": ij["center"], "made_at": made_at,
        "unit": unit, "stats": stats, "not_compared": not_compared, "score_items": score_items,
        "worst": worst_info, "only_ours": only_ours_info, "only_imagej": only_ij_info,
        "warnings": [{"code": w.get("code"), "message": w.get("message")} for w in res.get("warnings") or []],
    }
    _write_md(os.path.join(folder, "항목별_차이.md"), info)
    record = {
        "tool": "tools/imagej_crosscheck.py",
        "plantimg_version": __version__,
        "made_at": made_at,
        "photo": {"path": photo, "name": os.path.basename(photo), "width": width, "height": height},
        "imagej_csv": {"path": os.path.abspath(args.csv), "columns": ij["columns"], "rows": len(ij_rows),
                       "center_columns": list(ij["center"])},
        "recipe": {"id": recipe["id"], "name": recipe.get("name"), "engine_recipe": recipe["engine_recipe"],
                   "arguments": {k: v for k, v in akw.items() if k != "samples"},
                   "samples": akw.get("samples")},
        "scale": {"mm_per_px": scale, "unit": unit, "text": scale_text},
        "pairing": {"max_dist_px": max_dist, "rule": limit_text,
                    "order": "거리 오름차순, 같으면 이 프로그램 번호·ImageJ 행 순서. 한쪽에 이미 짝이 있으면 건너뜀"},
        "counts": {"ours": len(ours_rows), "imagej": len(ij_rows), "pairs": len(pairs),
                   "only_ours": len(only_ours), "only_imagej": len(only_ij)},
        "pairs": [{"label": int(ours_rows[i]["Label"]), "imagej_row": ij_rows[j]["row"], "distance_px": d}
                  for i, j, d in pairs],
        "only_ours": [int(ours_rows[i]["Label"]) for i in only_ours],
        "only_imagej": [ij_rows[j]["row"] for j in only_ij],
        "items": stats,
        "score_items": score_items,
        "worst": worst_info,
        "not_compared": not_compared,
        "warnings": info["warnings"],
        "analysis_conditions": cond,
    }
    with open(os.path.join(folder, "대조조건.json"), "w", encoding="utf-8") as f:
        json.dump(_clean(record), f, ensure_ascii=False, indent=1, allow_nan=False, default=_json_default)
    _say(TEXT["folder"] % folder)
    if not pairs:
        _say(TEXT["no_pairs"] % (len(ours_rows), len(ij_rows)))
        _say(TEXT["no_pairs_advice"])
        return EXIT_NO_PAIRS
    _say(TEXT["done"] % (len(pairs), len(ours_rows), len(ij_rows), len(only_ours), len(only_ij)))
    return EXIT_OK


def _clean(v):
    """JSON 에 쓸 수 없는 수(NaN, 무한대)를 None 으로 바꾼 사본."""
    if isinstance(v, dict):
        return {k: _clean(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_clean(x) for x in v]
    if isinstance(v, (float, np.floating)):
        return float(v) if math.isfinite(float(v)) else None
    return v


def _json_default(v):
    if isinstance(v, np.integer):
        return int(v)
    if isinstance(v, np.floating):
        return float(v)
    if isinstance(v, np.ndarray):
        return v.tolist()
    if isinstance(v, tuple):
        return list(v)
    raise TypeError(type(v).__name__)


def main(argv=None):
    """명령줄 입구. 종료 코드를 돌려줍니다(EXIT_OK, EXIT_BAD_INPUT, EXIT_NO_PAIRS)."""
    try:
        return _run(argv)
    except CrosscheckError as e:
        _say(e.message)
        if e.advice:
            _say(e.advice)
        return e.code


if __name__ == "__main__":
    sys.exit(main())
