"""SG 열 시험(tests/unit/test_export_sg.py)이 함께 쓰는 합성 장면, 내보내기 사례, 내보내기 지문(SHA-256).

모두 합성 장면입니다(실제 사진이 아닙니다). pytest 가 모으는 시험 파일이 아니라 도움 모듈입니다.

지문(export_fingerprint)
    결과 폴더의 CSV, 개체별_결과.xlsx 의 세 시트, 분석조건.json 을 다시 읽어 '바탕 커밋에도 있던 것'만 SHA-256 으로
    줄입니다. 실수는 float.hex() 로 적어 마지막 비트까지 견줍니다. 다음은 지문에 넣지 않습니다.
    - SG 3단계에서 더한 것: SG 여섯 열(시트 1·CSV), SG 평균·표준편차 열(시트 2), 시트 3 의 SG·까락·지경 제거 줄과
      SG 열 정의 줄, json 의 새 키(NEW_JSON_IMAGE_KEYS 등). 이 함수는 이름으로 골라 빼므로 바탕 결과에 쓰면 빼는 것이
      없습니다. 그래서 '새 결과에서 새것을 뺀 것 = 바탕 결과'가 '기존 열·줄·키가 같은 자리, 같은 값'이라는 뜻입니다.
    - SG 2단계에서 더한 키(thin_scenes.NEW_COUNT_KEYS, NEW_CONDITION_KEYS).
    - 실행할 때마다, 또는 PC 마다 다른 것: 임시 폴더 경로, 파이썬·운영체제·라이브러리 판, 프로그램 판, 내보낸 시각의
      시간대, 원본 PNG 의 크기와 SHA-256(PNG 압축은 PC 마다 다를 수 있음), conditions['versions'].
    - '열 순서' 글(SG 열이 있는 표에서 바뀜). 지문과 따로 'column_order' 에 글 그대로 적습니다.
    QA 그림은 넣지 않습니다(JPEG 바이트는 PC 마다 다를 수 있음. 이 단계에서 QA 그림 코드는 바꾸지 않았습니다).

바탕 지문 만들기(한 번만. 결과는 tests/unit/data/export_sg_base.json 에 고정합니다)
    <파이썬> tests/unit/export_sg_scenes.py <plantimg 가 든 저장소 뿌리> <나올 json>
    저장소 뿌리를 sys.path 맨 앞에 넣고 그 plantimg 와 그 tools/ 의 장면 도구로 내보낸 뒤 지문을 냅니다.
    2026-12-10 에 바탕 커밋 3bf6b07(SG 1단계 앞)을 git worktree 로 따로 꺼내 이 명령으로 만들었습니다.
"""

import csv
import datetime
import hashlib
import importlib.util
import json
import os
import sys
import tempfile

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))


def _load_thin_scenes():
    spec = importlib.util.spec_from_file_location("export_sg_thin_scenes", os.path.join(HERE, "thin_scenes.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


T = _load_thin_scenes()
S600 = T.S600
NOW = datetime.datetime(2026, 12, 10, 9, 30, 0)

# SG 열 이름(사용자 결정 2026-12-10 질문 B). 이 모듈 안에 따로 적은 목록입니다(구현의 상수를 쓰지 않음).
SG_NAMES = {
    "mm": ["길이_SG_mm", "폭_SG_mm", "장폭비_SG", "면적_SG_mm2", "둘레_SG_mm", "원형도_SG"],
    "px": ["길이_SG_px", "폭_SG_px", "장폭비_SG", "면적_SG_px2", "둘레_SG_px", "원형도_SG"],
}
SG_KEYS = ["SG_L", "SG_W", "SG_LWR", "SG_AS", "SG_PL", "SG_CS"]
_ALL_SG_NAMES = set(SG_NAMES["mm"]) | set(SG_NAMES["px"])
# SG 3단계에서 분석조건.json 에 더한 키
NEW_JSON_IMAGE_KEYS = ("thin_removed_px", "thin_removed_pieces", "sg_measured")
NEW_JSON_OUTPUT_KEYS = ("sg_columns",)
# SG 재수정(2026-12-10)에서 분석조건.json 맨 위에 더한 키(SG 열 요약 계산 글. SG 열이 없으면 null)
NEW_JSON_TOP_KEYS = ("summary_sg",)
# 실행·PC 마다 달라 지문에 넣지 않는 것
# (내보낸 시각은 NOW 로 고정하지만 이 PC 의 시간대가 붙으므로 PC 마다 다릅니다)
VOLATILE_TOP_KEYS = ("python", "os", "libraries", "program", "exported_at")
VOLATILE_IMAGE_KEYS = ("folder", "path", "size_bytes", "size_bytes_when_opened", "sha256")
VOLATILE_SHEET3_ITEMS = ("파이썬", "운영체제", "라이브러리", "프로그램", "내보낸 시각", "폴더", "파일 크기(바이트)",
                         "SHA-256")
COLUMN_ORDER_ITEM = "열 순서"


# ---------------------------------------------------------------------------
# 장면과 사례
# ---------------------------------------------------------------------------

def _tool(root, name):
    spec = importlib.util.spec_from_file_location("export_sg_" + name, os.path.join(root, "tools", name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# 정조 장면의 빈 칸(오른쪽 아래, 가운데 (1650, 1050))에 넣는 1 픽셀 굵기의 가로 선(121 px). ImageJ 정의로는 잴 수
# 있지만(넓이 121 px) SG 는 다각형 넓이가 0 이라 잴 수 없습니다(값 NaN). 최소 면적(600 dpi 에서 50 px)보다 큽니다.
LINE_ROW = 1050
LINE_COLS = (1590, 1711)


def paddy_with_line():
    mask, _ = T.paddy_scene()
    mask = mask.copy()
    assert not mask[LINE_ROW - 40:LINE_ROW + 41, LINE_COLS[0] - 40:LINE_COLS[1] + 40].any()
    mask[LINE_ROW, LINE_COLS[0]:LINE_COLS[1]] = True
    return mask


def scenes(root):
    """{이름: (H, W, 3) uint8}. 모두 합성입니다."""
    p3 = _tool(root, "phase3_qa")
    paddy, _ = T.paddy_scene()
    return {
        "현미 스캔": p3.make_seed_scan()[0],
        "정조 장면": T.to_rgb(paddy),
        "정조 장면+선": T.to_rgb(paddy_with_line()),
        "흐린 정조 장면": T.to_rgb(paddy, blur=1.5),
        "잎": p3.make_leaf_scan()[0],
        "줄기 단면": p3.make_stem_section()[0],
    }


# 사례: (이름, [(장면, 분석 인자)], 내보내기 인자). 분석 인자: recipe, split, scale(True = 600 dpi), samples, excluded.
CASES = [
    ("현미|종자|분리 켬|mm|Feret|5·12 뺌",
     [("현미 스캔", {"recipe": "종자", "split": True, "scale": True, "excluded": [5, 12]})],
     {"definition": "Feret", "recipe_name": "종자 형태"}),
    ("현미|종자|분리 끔|px|타원",
     [("현미 스캔", {"recipe": "종자", "split": False, "scale": False, "excluded": []})],
     {"definition": "타원", "recipe_name": "종자 형태"}),
    ("정조+선|종자|분리 끔|mm|사각형|3 뺌",
     [("정조 장면+선", {"recipe": "종자", "split": False, "scale": True, "excluded": [3]})],
     {"definition": "사각형", "recipe_name": "종자 형태"}),
    ("정조+선|종자|분리 켬|px|Feret|1·2 뺌",
     [("정조 장면+선", {"recipe": "종자", "split": True, "scale": False, "excluded": [1, 2]})],
     {"definition": "Feret", "recipe_name": "종자 형태"}),
    ("흐린 정조|표본색|종자|mm|Feret",
     [("흐린 정조 장면", {"recipe": "종자", "split": False, "scale": True, "excluded": [], "samples": True})],
     {"definition": "Feret", "recipe_name": "종자 형태"}),
    ("두 사진(현미, 정조+선)|종자|mm|Feret",
     [("현미 스캔", {"recipe": "종자", "split": False, "scale": True, "excluded": [4]}),
      ("정조 장면+선", {"recipe": "종자", "split": False, "scale": True, "excluded": []})],
     {"definition": "Feret", "recipe_name": "종자 형태"}),
    ("잎|잎|mm|Feret",
     [("잎", {"recipe": "잎", "split": False, "scale": True, "excluded": []})],
     {"definition": "Feret", "recipe_name": "잎 형태"}),
    ("줄기 단면|줄기 단면|px|타원|1 뺌",
     [("줄기 단면", {"recipe": "줄기 단면", "split": False, "scale": False, "excluded": [1]})],
     {"definition": "타원", "recipe_name": "줄기 단면"}),
]


def analyze(rgb, args):
    from plantimg.pipeline import analyze_image
    scale = S600 if args["scale"] else None
    settings = {"split": args["split"]}
    settings.update(args.get("settings") or {})
    if args.get("samples"):
        return analyze_image(rgb, samples=T.PADDY_SAMPLES, mm_per_px=scale, recipe=args["recipe"], settings=settings)
    return analyze_image(rgb, auto=True, mm_per_px=scale, recipe=args["recipe"], settings=settings)


def sha256_file(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def write_scene(folder, name, rgb):
    """장면을 PNG 로 씁니다(내보내기는 원본 파일을 다시 읽어 SHA-256 을 봅니다). 돌려주는 값: 경로."""
    from plantimg.api import write_image
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, name + ".png")
    if not os.path.exists(path):
        write_image(path, rgb)
    return path


def entry(path, result, excluded, scale):
    return {"path": path, "sha256": sha256_file(path), "result": result, "user_excluded": list(excluded),
            "scale": {"mm_per_px": S600, "method": "dpi", "source": "시험(600 dpi)"} if scale else None,
            "read_notes": [], "analyzed_at": "2026-12-10T09:00:00+09:00", "size_bytes": os.path.getsize(path)}


def run_case(case, rgbs, work, results=None):
    """사례 하나를 분석하고 내보냅니다. 돌려주는 값: (export_results 의 결과, [분석 결과]).

    results 를 주면({(장면, 인자 키): 결과}) 같은 분석을 다시 하지 않습니다."""
    from plantimg.export import export_results
    name, parts, kw = case
    src = os.path.join(work, "원본 사진")
    images = []
    used = []
    for scene, args in parts:
        key = (scene, json.dumps(args, ensure_ascii=False, sort_keys=True))
        if results is not None and key in results:
            res = results[key]
        else:
            res = analyze(rgbs[scene], args)
            if results is not None:
                results[key] = res
        path = write_scene(src, scene, rgbs[scene])
        images.append(entry(path, res, args["excluded"], args["scale"]))
        used.append(res)
    out = export_results(images, os.path.join(work, "결과"), now=NOW, **kw)
    return out, used


# ---------------------------------------------------------------------------
# 지문
# ---------------------------------------------------------------------------

def _canon(x):
    if isinstance(x, dict):
        return [[str(k), _canon(v)] for k, v in x.items()]         # 키 순서를 그대로 둡니다
    if isinstance(x, (list, tuple)):
        return [_canon(v) for v in x]
    if isinstance(x, (bool, np.bool_)):
        return bool(x)
    if isinstance(x, (int, np.integer)):
        return int(x)
    if isinstance(x, (float, np.floating)):
        return "f:" + float(x).hex()
    if isinstance(x, datetime.datetime):
        return "d:" + x.isoformat()
    if x is None or isinstance(x, str):
        return x
    raise TypeError("지문에 넣을 수 없는 값입니다: %r" % (type(x),))


def _sha(x):
    text = json.dumps(_canon(x), ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _is_sg_summary(name):
    return any(name in ("평균_" + n, "표준편차_" + n) for n in _ALL_SG_NAMES)


def _is_new_sheet3_item(item):
    item = str(item)
    if item.startswith("까락·지경 제거") or item.startswith("SG 열"):
        return True
    return item.startswith("열 정의: ") and item[len("열 정의: "):] in _ALL_SG_NAMES


def read_csv(folder):
    with open(os.path.join(folder, "개체별_결과.csv"), encoding="utf-8-sig", newline="") as f:
        return list(csv.reader(f))


def read_sheets(folder):
    from openpyxl import load_workbook
    wb = load_workbook(os.path.join(folder, "개체별_결과.xlsx"))
    return {ws.title: [list(r) for r in ws.iter_rows(values_only=True)] for ws in wb.worksheets}


def old_columns(header, rows, is_new):
    keep = [j for j, h in enumerate(header) if not is_new(h)]
    return [header[j] for j in keep], [[r[j] for j in keep] for r in rows]


def strip_json(d):
    """분석조건.json 에서 새 키와 실행마다 다른 것을 뺀 사본. Phase 10 알림도 뺍니다(thin_scenes.without_phase10_json)."""
    d = T.without_phase10_json(d)
    out = {k: v for k, v in d.items() if k not in VOLATILE_TOP_KEYS and k != "column_order"
           and k not in NEW_JSON_TOP_KEYS}
    out["output"] = {k: v for k, v in d["output"].items() if k not in NEW_JSON_OUTPUT_KEYS}
    out["columns"] = [c for c in d["columns"] if c["name"] not in _ALL_SG_NAMES]
    out["summary_columns"] = [n for n in d["summary_columns"] if not _is_sg_summary(n)]
    images = []
    for im in d["images"]:
        im = {k: v for k, v in im.items() if k not in VOLATILE_IMAGE_KEYS and k not in NEW_JSON_IMAGE_KEYS}
        im["settings"] = {k: v for k, v in im["settings"].items() if k not in T.NEW_CONDITION_KEYS}
        im["counts"] = {k: v for k, v in im["counts"].items() if k not in T.NEW_COUNT_KEYS}
        cond = dict(im["conditions"])
        cond.pop("versions", None)
        cond["objects"] = {k: v for k, v in cond["objects"].items() if k not in T.NEW_CONDITION_KEYS}
        im["conditions"] = cond
        images.append(im)
    out["images"] = images
    return out


def export_fingerprint(folder):
    """결과 폴더의 지문(바탕 커밋에도 있던 것만). 돌려주는 값: dict(JSON 으로 쓸 수 있음)."""
    rows = read_csv(folder)
    csv_header, csv_rows = old_columns(rows[0], rows[1:], lambda h: h in _ALL_SG_NAMES)
    sheets = read_sheets(folder)
    s1 = sheets["개체별 값"]
    s1_header, s1_rows = old_columns(s1[0], s1[1:], lambda h: h in _ALL_SG_NAMES)
    s2 = sheets["영상별 요약"]
    s2_header, s2_rows = old_columns(s2[0], s2[1:], _is_sg_summary)
    s3 = sheets["분석 조건"]
    order = [r[2] for r in s3[1:] if r[1] == COLUMN_ORDER_ITEM]
    s3_rows = [r for r in s3[1:] if r[1] not in VOLATILE_SHEET3_ITEMS and r[1] != COLUMN_ORDER_ITEM
               and not _is_new_sheet3_item(r[1])]
    with open(os.path.join(folder, "분석조건.json"), encoding="utf-8") as f:
        d = json.load(f)
    return {
        "csv_header": csv_header,
        "csv_rows": _sha(csv_rows),
        "n_rows": len(csv_rows),
        "sheet1_header": s1_header,
        "sheet1": _sha(s1_rows),
        "sheet2_header": s2_header,
        "sheet2": _sha(s2_rows),
        "sheet3": _sha(s3_rows),
        "sheet3_items": [r[1] for r in s3_rows],
        "json": _sha(strip_json(d)),
        "column_order": order,
        "json_column_order": d.get("column_order"),
    }


def all_fingerprints(root, work):
    rgbs = scenes(root)
    out = {}
    for case in CASES:
        folder = os.path.join(work, "사례 %02d" % len(out))
        res, _ = run_case(case, rgbs, folder)
        out[case[0]] = export_fingerprint(res["folder"])
    return out


def main(argv):
    if len(argv) != 2:
        sys.stderr.write("쓰는 법: python tests/unit/export_sg_scenes.py <저장소 뿌리> <나올 json>\n")
        return 2
    root = os.path.abspath(argv[0])
    sys.path.insert(0, root)
    import plantimg
    where = os.path.dirname(os.path.dirname(os.path.abspath(plantimg.__file__)))
    if os.path.normcase(where) != os.path.normcase(root):
        raise SystemExit("plantimg 를 %s 가 아니라 %s 에서 읽었습니다." % (root, where))
    import subprocess
    try:
        commit = subprocess.run(["git", "-C", root, "rev-parse", "--short", "HEAD"], capture_output=True,
                                text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        commit = None
    with tempfile.TemporaryDirectory(prefix="export_sg_base_") as work:
        cases = all_fingerprints(root, work)
    record = {
        "note": "합성 장면을 내보낸 결과의 지문(SHA-256). tests/unit/export_sg_scenes.py 로 만들었습니다. 실제 사진이 "
                "아닙니다.",
        "commit": commit,
        "plantimg_version": plantimg.__version__,
        "python": sys.version.split()[0],
        "numpy": np.__version__,
        "cases": cases,
    }
    with open(argv[1], "w", encoding="utf-8") as f:
        json.dump(record, f, ensure_ascii=False, indent=1)
        f.write("\n")
    sys.stdout.write("%d 건을 %s 에 적었습니다.\n" % (len(cases), argv[1]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
