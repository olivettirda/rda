"""Phase 6 '부분 영역을 쓰지 않으면 내보내기가 바탕(23108ed)과 같음' 시험(test_export_p6_unchanged.py)의 도움 모듈.

pytest 가 모으는 시험 파일이 아닙니다. 모두 합성 장면입니다(실제 사진이 아닙니다). 설계 DESIGN_P6 5.9.

지문
    export_p5_scenes.full_fingerprint 와 빼는 목록을 그대로 씁니다(새 열·줄·키를 빼지 않음). 판을 0.4.0 으로 올려도
    '프로그램' 줄과 json program 은 원래 빼는 목록에 있어 지문에 들지 않습니다. CSV(csv_bytes)는 바이트까지 견줍니다.
    덧붙여 결과 폴더에 '영역' 폴더가 있는지(has_regions_dir)를 적습니다.

사례
    1. export_sg_scenes.CASES 전부(엔진 직접 내보내기)
    2. 세션 seed_shape(분리 켬, 3 뺌). export_p5_scenes.session_fingerprint 와 같은 걸음
    3. 세션 seed_color(표본색 셋)
    4. 세션 leaf_lesion(표본색 넷)
    5. 세션 섞임(seed_shape 한 장 + leaf_lesion 한 장)
    세션은 Session(**extra) 로 만듭니다. 그 트리의 Session 이 part_recipes·regions_dir 인자를 받으면
    {"part_recipes": True, "regions_dir": <임시>/영역}, 받지 않으면 {} 입니다(inspect.signature 로 판단).

바탕 지문 만들기(한 번만. 결과는 tests/unit/data/export_p6_base.json 에 고정)
    <파이썬> tests/unit/export_p6_scenes.py <plantimg 가 든 저장소 뿌리> <나올 json>
    저장소 뿌리를 sys.path 맨 앞에 넣고 그 plantimg 로 내보냅니다. 2026-12-20 에 `git archive 23108ed` 를 따로 푼
    트리에서 만들었습니다(가지를 바꾸지 않음).
"""

import importlib.util
import inspect
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))

SESSION_CASES = ("세션|seed_shape|분리 켬|mm|3 뺌", "세션|seed_color|표본 셋", "세션|leaf_lesion|표본 넷",
                 "세션|섞임|seed_shape + leaf_lesion")
SEED_ORDER = ["배경", "투명부", "백색부"]
LEAF_ORDER = ["배경", "건전", "황화", "괴사"]


def _mods():
    if HERE not in sys.path:
        sys.path.insert(1, HERE)
    import export_p5_scenes
    import export_sg_scenes
    return export_p5_scenes, export_sg_scenes


def fingerprint(folder, session=False):
    """export_p5_scenes.full_fingerprint + '영역' 폴더가 있는지."""
    P, _ = _mods()
    out = P.full_fingerprint(folder, session=session)
    out["has_regions_dir"] = os.path.isdir(os.path.join(folder, "영역"))
    return out


def case_fingerprints(root, work):
    """export_sg_scenes.CASES 를 고정 시각으로 내보낸 지문 {사례 이름: 지문}."""
    _, E = _mods()
    rgbs = E.scenes(root)
    out = {}
    for case in E.CASES:
        folder = os.path.join(work, "사례 %02d" % len(out))
        res, _ = E.run_case(case, rgbs, folder)
        out[case[0]] = fingerprint(res["folder"])
    return out


def _session_extra(work):
    from plantimg.app.session import Session
    params = inspect.signature(Session).parameters
    if "part_recipes" in params and "regions_dir" in params:
        return {"part_recipes": True, "regions_dir": os.path.join(work, "영역")}
    return {}


def _phase5_scenes(root, base):
    spec = importlib.util.spec_from_file_location("plantimg_phase5_scenes_p6", os.path.join(root, "tools",
                                                                                           "phase5_scenes.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    truth = mod.make(base)
    for key in ("leaf", "seed"):
        truth[key]["path"] = os.path.join(base, *truth[key]["file"].split("/"))
    return truth


def _client(work, name):
    if HERE not in sys.path:
        sys.path.insert(1, HERE)
    from test_app_api import COOKIE, PORT, TOKEN, Api

    from plantimg.app.server import create_app
    from plantimg.app.session import Session
    session = Session(results_dir=os.path.join(work, name), app_info={"program": "plantimg", "version": "시험"},
                      memory_probe=lambda: None, **_session_extra(work))
    app = create_app(token=TOKEN, cookie=COOKIE, port=PORT, session=session, reveal=None, dialog_runner=None,
                     dialog_platform="linux", run_id="시험")
    return session, Api(app)


def _put_recipe(api, recipe, image_id):
    r = api.put("/api/recipe", {"recipe": recipe, "image_id": image_id, "base_version": api.version(image_id)})
    assert r.status_code == 200, r.get_json()


def _pick(api, image_id, points, order):
    for name in order:
        x, y = points[name]
        r = api.post("/api/images/%s/samples" % image_id,
                     {"action": "add_point", "category": name, "x": x, "y": y,
                      "base_version": api.version(image_id)})
        assert r.status_code == 200, r.get_json()


def _seed_scan(root, work):
    _, E = _mods()
    p3 = E._tool(root, "phase3_qa")
    src = os.path.join(work, "세션 원본")
    os.makedirs(src, exist_ok=True)
    path = os.path.join(src, "현미 스캔 600dpi.png")
    from plantimg.api import write_image
    write_image(path, p3.make_seed_scan()[0])
    p3._add_png_dpi(path, 600)
    return path


def session_fingerprints(root, work):
    """세션 사례 넷의 지문 {사례 이름: 지문}."""
    out = {}
    seed_path = _seed_scan(root, work)
    truth = _phase5_scenes(root, os.path.join(work, "색 장면"))
    # 2. seed_shape(분리 켬, 3 뺌)
    session, api = _client(work, "결과 가")
    try:
        (pid,) = api.open(seed_path)
        api.load(pid)
        api.analyze(pid, settings={"split": True})
        r = api.edit(pid, "exclude", [3])
        assert r.status_code == 200, r.get_json()
        res = api.done(api.post("/api/export", {}))
        out[SESSION_CASES[0]] = fingerprint(res["folder"], session=True)
    finally:
        session.close()
    # 3. seed_color(표본 셋)
    session, api = _client(work, "결과 나")
    try:
        (pid,) = api.open(truth["seed"]["path"])
        _put_recipe(api, "seed_color", pid)
        api.load(pid)
        _pick(api, pid, truth["seed"]["points"], SEED_ORDER)
        api.analyze(pid)
        res = api.done(api.post("/api/export", {}))
        out[SESSION_CASES[1]] = fingerprint(res["folder"], session=True)
    finally:
        session.close()
    # 4. leaf_lesion(표본 넷)
    session, api = _client(work, "결과 다")
    try:
        (pid,) = api.open(truth["leaf"]["path"])
        _put_recipe(api, "leaf_lesion", pid)
        api.load(pid)
        _pick(api, pid, truth["leaf"]["points"], LEAF_ORDER)
        api.analyze(pid)
        res = api.done(api.post("/api/export", {}))
        out[SESSION_CASES[2]] = fingerprint(res["folder"], session=True)
    finally:
        session.close()
    # 5. 섞임(seed_shape + leaf_lesion)
    session, api = _client(work, "결과 라")
    try:
        a, b = api.open(seed_path, truth["leaf"]["path"])
        api.load(a)
        api.analyze(a)
        _put_recipe(api, "leaf_lesion", b)
        api.load(b)
        _pick(api, b, truth["leaf"]["points"], LEAF_ORDER)
        api.analyze(b)
        res = api.done(api.post("/api/export", {}))
        out[SESSION_CASES[3]] = fingerprint(res["folder"], session=True)
    finally:
        session.close()
    return out


def main(argv):
    if len(argv) != 2:
        sys.stderr.write("쓰는 법: python tests/unit/export_p6_scenes.py <저장소 뿌리> <나올 json>\n")
        return 2
    root = os.path.abspath(argv[0])
    sys.path.insert(0, root)
    import numpy as np

    import plantimg
    where = os.path.dirname(os.path.dirname(os.path.abspath(plantimg.__file__)))
    if os.path.normcase(where) != os.path.normcase(root):
        raise SystemExit("plantimg 를 %s 가 아니라 %s 에서 읽었습니다." % (root, where))
    with tempfile.TemporaryDirectory(prefix="export_p6_base_") as work:
        cases = case_fingerprints(root, work)
        cases.update(session_fingerprints(root, work))
    record = {
        "note": "합성 장면을 내보낸 결과의 지문(SHA-256). tests/unit/export_p6_scenes.py 로 만들었습니다. 실제 사진이 "
                "아닙니다.",
        "base": "23108ed",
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
