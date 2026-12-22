"""종자 결과와 잎·줄기 단면 결과를 한 번에 내보내기(V-NUM-02, 2026-12-10) 시험이 함께 쓰는 사례와 지문.

tests/unit/test_export_sg_mixed.py 가 씁니다. pytest 가 모으는 시험 파일이 아니라 도움 모듈입니다. 장면은 모두 합성
(tests/unit/export_sg_scenes.py 의 scenes)이고 실제 사진이 아닙니다.

지문 둘
    - 기존 열 지문: export_sg_scenes.export_fingerprint 그대로(SG 3단계 이후에 더한 열·줄·키를 이름으로 골라 뺀 것).
      섞인 내보내기에만 더한 json 키(NEW_MIXED_JSON_TOP_KEYS)도 함께 뺍니다. 바탕 커밋 3bf6b07(SG 앞)은 섞인
      내보내기를 받았으므로, 같은 사례를 그 커밋으로 내보낸 지문과 견줍니다.
    - 전체 지문(full_fingerprint): CSV 파일의 바이트, 두 엑셀 파일의 세 시트의 모든 칸(값과 형식), 서식 파일의 굵은
      머리글·첫 행 고정·자동 필터, 분석조건.json 전체. 실행·PC 마다 다른 것(export_sg_scenes.VOLATILE_*: 임시 폴더
      경로, 판, 시간대, 원본 PNG 의 크기·SHA-256)만 뺍니다. 잎만·종자만 내보낸 결과가 이번 수정 앞(ff678f4)과 같은지
      봅니다. QA 그림(JPEG)은 PC 마다 바이트가 다를 수 있어 넣지 않고, 시험 안에서 같은 실행의 두 결과끼리 견줍니다.

기준 지문 만들기(한 번만. 결과는 tests/unit/data/export_sg_mixed_base.json 에 고정합니다)
    <파이썬> tests/unit/export_sg_mixed_scenes.py mixed <바탕 3bf6b07 저장소 뿌리> <나올 json>
    <파이썬> tests/unit/export_sg_mixed_scenes.py single <ff678f4 저장소 뿌리> <나올 json>
    <파이썬> tests/unit/export_sg_mixed_scenes.py merge <mixed json> <single json> <나올 json>
    저장소 뿌리를 sys.path 맨 앞에 넣고 그 plantimg 와 그 tools/ 의 장면 도구로 내보냅니다(이 모듈과
    export_sg_scenes.py 는 이 폴더의 것을 씁니다). 2026-12-10 에 두 커밋을 git worktree 로 따로 꺼내 만들었습니다.
"""

import hashlib
import importlib.util
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))


def _load_export_sg_scenes():
    spec = importlib.util.spec_from_file_location("export_sg_mixed_base_scenes",
                                                  os.path.join(HERE, "export_sg_scenes.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


E = _load_export_sg_scenes()

# 섞인 내보내기(SG 값이 있는 사진과 없는 사진이 함께)에만 더한 분석조건.json 의 맨 위 키
NEW_MIXED_JSON_TOP_KEYS = ("sg_mixed",)

_SEED_MM = {"recipe": "종자", "split": False, "scale": True}
_LEAF_MM = {"recipe": "잎", "split": False, "scale": True, "excluded": []}

# 사례: (이름, [(장면, 분석 인자)], 내보내기 인자). 형식은 export_sg_scenes.CASES 와 같습니다.
# 모두 바탕 커밋 3bf6b07 에도 있던 정의(Feret, 타원, 사각형)만 씁니다.
MIXED_CASES = [
    ("종자+잎|mm|Feret|5 뺌",
     [("현미 스캔", dict(_SEED_MM, excluded=[5])),
      ("잎", dict(_LEAF_MM))],
     {"definition": "Feret", "recipe_name": "섞음"}),
    ("잎+정조+선(잎 먼저)|mm|타원|3 뺌",
     [("잎", dict(_LEAF_MM)),
      ("정조 장면+선", dict(_SEED_MM, excluded=[3]))],
     {"definition": "타원", "recipe_name": "섞음"}),
    ("줄기 단면+현미|px|사각형|분리 켬|1 뺌",
     [("줄기 단면", {"recipe": "줄기 단면", "split": False, "scale": False, "excluded": [1]}),
      ("현미 스캔", {"recipe": "종자", "split": True, "scale": False, "excluded": []})],
     {"definition": "사각형", "recipe_name": "섞음"}),
    ("잎+현미+줄기 단면|mm|Feret|12 뺌",
     [("잎", dict(_LEAF_MM)),
      ("현미 스캔", dict(_SEED_MM, excluded=[12])),
      ("줄기 단면", {"recipe": "줄기 단면", "split": False, "scale": True, "excluded": []})],
     {"definition": "Feret", "recipe_name": "섞음"}),
]


def with_definition(case, definition, suffix):
    """사례의 정의만 바꾼 사본(이름 끝에 suffix)."""
    name, parts, kw = case
    return (name + suffix, parts, dict(kw, definition=definition))


# ---------------------------------------------------------------------------
# 지문
# ---------------------------------------------------------------------------

def old_fingerprint(folder):
    """기존 열 지문(export_sg_scenes.export_fingerprint). 섞인 내보내기에만 있는 json 키도 뺍니다."""
    keep = E.NEW_JSON_TOP_KEYS
    E.NEW_JSON_TOP_KEYS = tuple(keep) + NEW_MIXED_JSON_TOP_KEYS
    try:
        return E.export_fingerprint(folder)
    finally:
        E.NEW_JSON_TOP_KEYS = keep


def _sheet_cells(ws):
    rows = []
    for row in ws.iter_rows():
        rows.append([[c.data_type, c.value, bool(c.font is not None and c.font.b)] for c in row])
    return rows


def _book(path):
    from openpyxl import load_workbook
    wb = load_workbook(path)
    out = []
    for ws in wb.worksheets:
        cells = _sheet_cells(ws)
        if ws.title == "분석 조건":
            cells = [cells[0]] + [r for r in cells[1:] if r[1][1] not in E.VOLATILE_SHEET3_ITEMS]
        out.append({"title": ws.title, "freeze": ws.freeze_panes, "filter": ws.auto_filter.ref, "cells": cells})
    return out


def _json_without_volatile(d):
    d = E.T.without_phase10_json(d)           # Phase 10(2026-12-22) 알림은 바탕에 없으므로 뺍니다(thin_scenes 설명)
    out = {k: v for k, v in d.items() if k not in E.VOLATILE_TOP_KEYS}
    images = []
    for im in d["images"]:
        im = {k: v for k, v in im.items() if k not in E.VOLATILE_IMAGE_KEYS}
        cond = dict(im["conditions"])
        cond.pop("versions", None)
        im["conditions"] = cond
        images.append(im)
    out["images"] = images
    return out


def full_fingerprint(folder):
    """전체 지문(실행·PC 마다 다른 것만 뺌). 돌려주는 값: dict(JSON 으로 쓸 수 있음)."""
    with open(os.path.join(folder, "개체별_결과.csv"), "rb") as f:
        csv_bytes = f.read()
    with open(os.path.join(folder, "분석조건.json"), encoding="utf-8") as f:
        d = json.load(f)
    return {
        "files": sorted(os.listdir(folder)),
        "qa": sorted(os.listdir(os.path.join(folder, "QA"))),
        "csv_bytes": hashlib.sha256(csv_bytes).hexdigest(),
        "xlsx": E._sha(_book(os.path.join(folder, "개체별_결과.xlsx"))),
        "xlsx_formatted": E._sha(_book(os.path.join(folder, "개체별_결과_서식.xlsx"))),
        "json": E._sha(_json_without_volatile(d)),
    }


# ---------------------------------------------------------------------------
# 기준 지문 만들기
# ---------------------------------------------------------------------------

def _use_root(root):
    root = os.path.abspath(root)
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
    import numpy as np
    return root, {"commit": commit, "plantimg_version": plantimg.__version__, "python": sys.version.split()[0],
                  "numpy": np.__version__}


def _run_all(root, cases, fingerprint):
    rgbs = E.scenes(root)
    out = {}
    cache = {}
    with tempfile.TemporaryDirectory(prefix="export_sg_mixed_") as work:
        for k, case in enumerate(cases):
            res, _ = E.run_case(case, rgbs, os.path.join(work, "사례 %02d" % k), cache)
            out[case[0]] = fingerprint(res["folder"])
    return out


def main(argv):
    if len(argv) < 3 or argv[0] not in ("mixed", "single", "merge"):
        sys.stderr.write(__doc__)
        return 2
    if argv[0] == "merge":
        parts = []
        for p in argv[1:3]:
            with open(p, encoding="utf-8") as f:
                parts.append(json.load(f))
        record = {
            "note": "합성 장면을 내보낸 결과의 지문(SHA-256). tests/unit/export_sg_mixed_scenes.py 로 만들었습니다. "
                    "실제 사진이 아닙니다.",
            "mixed": parts[0],
            "single": parts[1],
        }
        target = argv[3]
    else:
        root, info = _use_root(argv[1])
        if argv[0] == "mixed":
            cases = _run_all(root, MIXED_CASES, E.export_fingerprint)
        else:
            cases = _run_all(root, E.CASES, full_fingerprint)
        record = dict(info, cases=cases)
        target = argv[2]
    with open(target, "w", encoding="utf-8") as f:
        json.dump(record, f, ensure_ascii=False, indent=1)
        f.write("\n")
    sys.stdout.write("%s 에 적었습니다.\n" % target)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
