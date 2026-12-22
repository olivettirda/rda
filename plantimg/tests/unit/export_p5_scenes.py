"""Phase 5 '색 열을 켜지 않은 내보내기는 바탕(1bf70fc)과 같음' 시험(test_export_p5_unchanged.py)의 도움 모듈.

pytest 가 모으는 시험 파일이 아닙니다. 모두 합성 장면입니다(실제 사진이 아닙니다).

지문(full_fingerprint)
    export_sg_scenes 의 지문과 달리 새 열·줄·키를 빼지 않습니다(Phase 5 는 색 열을 켜지 않으면 아무것도 더하지
    않아야 하므로). 넣는 것: CSV 바이트의 SHA-256, 개체별_결과.xlsx 세 시트의 모든 칸 값, 분석조건.json 전체(아래
    '실행·PC 마다 다른 것'만 뺌, 'recipe' 는 'file' 까지 포함, DESIGN_P5 6.2 ⑥).
    실행·PC 마다 다른 것(export_sg_scenes 의 빼는 목록 그대로): json 맨 위 python·os·libraries·program·exported_at,
    images[] 의 folder·path·size_bytes·size_bytes_when_opened·sha256, conditions['versions'], 시트 3 의 파이썬·운영체제·
    라이브러리·프로그램·내보낸 시각·폴더·파일 크기(바이트)·SHA-256 줄. 세션 경로는 여기에 더해 분석 시각(json
    images[].analyzed_at, 시트 3 '분석 시각')과 결과 폴더 이름(json output.folder_name, 시각이 들어감)을 뺍니다.
    QA 그림은 넣지 않습니다(JPEG 바이트는 PC 마다 다를 수 있음).
    Phase 10(2026-12-22)의 알림('odd_shape_objects'·'short_pieces')은 바탕에 없어 분석조건.json 에서 뺍니다
    (thin_scenes.without_phase10_json). CSV·엑셀은 Phase 10 이 바꾸지 않으므로 그대로 견줍니다.

바탕 지문 만들기(한 번만. 결과는 tests/unit/data/export_p5_base.json 에 고정)
    <파이썬> tests/unit/export_p5_scenes.py <plantimg 가 든 저장소 뿌리> <나올 json>
    저장소 뿌리를 sys.path 맨 앞에 넣고 그 plantimg 로 내보냅니다. 2026-12-20 에 `git archive 1bf70fc` 를 따로 푼
    트리에서 만들었습니다(가지를 바꾸지 않음).
"""

import csv
import hashlib
import io
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))

VOLATILE_TOP_KEYS = ("python", "os", "libraries", "program", "exported_at")
VOLATILE_IMAGE_KEYS = ("folder", "path", "size_bytes", "size_bytes_when_opened", "sha256")
VOLATILE_SHEET3_ITEMS = ("파이썬", "운영체제", "라이브러리", "프로그램", "내보낸 시각", "폴더", "파일 크기(바이트)",
                         "SHA-256")
SESSION_VOLATILE_SHEET3_ITEMS = VOLATILE_SHEET3_ITEMS + ("분석 시각",)


def _sg():
    if HERE not in sys.path:
        sys.path.insert(1, HERE)
    import export_sg_scenes
    return export_sg_scenes


def _sha_bytes(data):
    return hashlib.sha256(data).hexdigest()


# Phase 9 갈래 S(용지 축척)가 세션의 축척 기록에 더한 키. 용지 축척이 아니면 paper_mm·size_px 는 None 이고, file.size_px 는
# 파일 머리에서 읽은 사진 크기입니다. 바탕(1bf70fc·23108ed)에는 없는 키라 지문에서 뺍니다. 용지 축척(method 'paper')인
# 기록은 빼지 않습니다(그러면 지문이 달라져 시험이 알립니다. 이 장면들은 A4 비가 아니라 용지 축척이 되지 않습니다).
PAPER_SCALE_KEYS = ("paper_mm", "size_px")


def _scale_without_paper_keys(scale):
    if not isinstance(scale, dict) or scale.get("method") == "paper":
        return scale
    out = {k: v for k, v in scale.items() if not (k in PAPER_SCALE_KEYS and v is None)}
    if isinstance(out.get("file"), dict):
        out["file"] = {k: v for k, v in out["file"].items() if k != "size_px"}
    return out


def full_fingerprint(folder, session=False):
    """결과 폴더의 지문(새 열·줄·키를 빼지 않음). 돌려주는 값: JSON 으로 쓸 수 있는 dict."""
    E = _sg()
    with open(os.path.join(folder, "개체별_결과.csv"), "rb") as f:
        csv_bytes = f.read()
    header = next(csv.reader(io.StringIO(csv_bytes.decode("utf-8-sig"))))
    sheets = E.read_sheets(folder)
    volatile3 = SESSION_VOLATILE_SHEET3_ITEMS if session else VOLATILE_SHEET3_ITEMS
    s3 = [r for r in sheets["분석 조건"][1:] if r[1] not in volatile3]
    with open(os.path.join(folder, "분석조건.json"), encoding="utf-8") as f:
        d = json.load(f)
    d = E.T.without_phase10_json(d)           # Phase 10(2026-12-22) 알림은 바탕에 없으므로 뺍니다(thin_scenes 설명)
    out = {k: v for k, v in d.items() if k not in VOLATILE_TOP_KEYS}
    out["output"] = dict(d["output"])
    if session:
        out["output"].pop("folder_name", None)
    images = []
    for im in d["images"]:
        im = {k: v for k, v in im.items() if k not in VOLATILE_IMAGE_KEYS}
        if session:
            im.pop("analyzed_at", None)
        cond = dict(im["conditions"])
        cond.pop("versions", None)
        im["conditions"] = cond
        im["scale"] = _scale_without_paper_keys(im.get("scale"))
        images.append(im)
    out["images"] = images
    return {
        "csv_bytes": _sha_bytes(csv_bytes),
        "csv_header": header,
        "sheet1_header": list(sheets["개체별 값"][0]),
        "sheet1": E._sha(sheets["개체별 값"]),
        "sheet2_header": list(sheets["영상별 요약"][0]),
        "sheet2": E._sha(sheets["영상별 요약"]),
        "sheet3": E._sha(s3),
        "sheet3_items": [r[1] for r in s3],
        "json": E._sha(out),
        "json_keys": sorted(out),
        "json_recipe": out.get("recipe"),
    }


def case_fingerprints(root, work):
    """export_sg_scenes.CASES 를 고정 시각으로 내보낸 지문 {사례 이름: 지문}."""
    E = _sg()
    rgbs = E.scenes(root)
    out = {}
    for case in E.CASES:
        folder = os.path.join(work, "사례 %02d" % len(out))
        res, _ = E.run_case(case, rgbs, folder)
        out[case[0]] = full_fingerprint(res["folder"])
    return out


def session_fingerprint(root, work):
    """세션 경로(Flask 손님으로 열기 → 준비 → 분석 → 한 물체 빼기 → 내보내기)의 seed_shape 내보내기 지문."""
    E = _sg()
    if HERE not in sys.path:
        sys.path.insert(1, HERE)
    from test_app_api import COOKIE, PORT, TOKEN, Api

    from plantimg.app.server import create_app
    from plantimg.app.session import Session
    p3 = E._tool(root, "phase3_qa")
    src = os.path.join(work, "세션 원본")
    os.makedirs(src, exist_ok=True)
    path = os.path.join(src, "현미 스캔 600dpi.png")
    from plantimg.api import write_image
    write_image(path, p3.make_seed_scan()[0])
    p3._add_png_dpi(path, 600)
    session = Session(results_dir=os.path.join(work, "세션 결과"),
                      app_info={"program": "plantimg", "version": "시험"}, memory_probe=lambda: None)
    try:
        app = create_app(token=TOKEN, cookie=COOKIE, port=PORT, session=session, reveal=None, dialog_runner=None,
                         dialog_platform="linux", run_id="시험")
        api = Api(app)
        (pid,) = api.open(path)
        api.load(pid)
        api.analyze(pid, settings={"split": True})
        r = api.edit(pid, "exclude", [3])
        assert r.status_code == 200, r.get_json()
        out = api.done(api.post("/api/export", {}))
        return full_fingerprint(out["folder"], session=True)
    finally:
        session.close()


def main(argv):
    if len(argv) != 2:
        sys.stderr.write("쓰는 법: python tests/unit/export_p5_scenes.py <저장소 뿌리> <나올 json>\n")
        return 2
    root = os.path.abspath(argv[0])
    sys.path.insert(0, root)
    import numpy as np

    import plantimg
    where = os.path.dirname(os.path.dirname(os.path.abspath(plantimg.__file__)))
    if os.path.normcase(where) != os.path.normcase(root):
        raise SystemExit("plantimg 를 %s 가 아니라 %s 에서 읽었습니다." % (root, where))
    with tempfile.TemporaryDirectory(prefix="export_p5_base_") as work:
        cases = case_fingerprints(root, work)
        cases["세션|seed_shape|분리 켬|mm|3 뺌"] = session_fingerprint(root, work)
    record = {
        "note": "합성 장면을 내보낸 결과의 지문(SHA-256). tests/unit/export_p5_scenes.py 로 만들었습니다. 실제 사진이 "
                "아닙니다.",
        "base": "1bf70fc",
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
