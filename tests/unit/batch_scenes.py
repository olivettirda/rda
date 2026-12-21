"""Phase 7 일괄 처리 시험(test_batch_*.py)의 도움 모듈. pytest 가 모으는 시험 파일이 아닙니다(DESIGN_P7 7장).

- 합성 사진 폴더: tools/phase7_scenes.make_folder 를 그대로 부릅니다(7.1). 실제 사진이 아닙니다.
- 재현성 견줌(4.4 '재현성의 뜻' 1~6): compare_results(A, B). 휘발 목록은 이 모듈의 상수 셋 하나로만 씁니다.
- 명령줄 하위 프로세스: run_cli(…)
- 세션 손님: client(…)(Session(part_recipes=True, regions_dir, my_recipes_dir) + Flask 손님)
"""

import copy
import csv
import importlib.util
import io
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

# 재현성 4번: 분석조건.json 에서 지우는 키(설계 4.4, C-20)
VOLATILE_JSON_TOP = ("python", "os", "libraries", "program", "app", "exported_at", "batch")
VOLATILE_JSON_IMAGE = ("folder", "path", "size_bytes", "size_bytes_when_opened", "sha256_checked_at_export",
                       "analyzed_at")
# 재현성 6번: 영역 json 에서 지우는 키(C-06)
VOLATILE_REGION_KEYS = ("saved_at", "analysis")
# 재현성 3번: 시트 3 에서 빼는 줄(기존 지문 시험의 목록 + 분석 시각 + 명령줄이 더하는 두 줄)
VOLATILE_SHEET3_ITEMS = ("파이썬", "운영체제", "라이브러리", "프로그램", "내보낸 시각", "폴더", "파일 크기(바이트)",
                         "SHA-256", "분석 시각", "일괄 처리", "일괄 처리 실패 사진 수")
DROP_COUNT_ITEMS = ("사진 수", "개체별 값 행 수")
FAILURE_FILE = "실패_목록.csv"
WAIT_S = 120


def _tool(name):
    spec = importlib.util.spec_from_file_location("plantimg_" + name, os.path.join(ROOT, "tools", name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def make_folder(base, n=100, **kw):
    """7.1 의 합성 사진 폴더. 돌려주는 값은 tools/phase7_scenes.make_folder 의 dict 그대로."""
    return _tool("phase7_scenes").make_folder(str(base), n=n, **kw)


def phase5_scenes(base):
    truth = _tool("phase5_scenes").make(str(base))
    for key in ("leaf", "seed"):
        truth[key]["path"] = os.path.join(str(base), *truth[key]["file"].split("/"))
    return truth


def phase6_scenes(base):
    return _tool("phase6_scenes").make(str(base))


# -- 명령줄 ---------------------------------------------------------------------------

def cli_env(extra=None):
    env = dict(os.environ)
    env["PYTHONPATH"] = ROOT + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    env.pop(_gate_env(), None)
    env["PYTHONIOENCODING"] = "utf-8"
    if extra:
        env.update(extra)
    return env


def _gate_env():
    return "PLANTIMG_BATCH_TEST_GATE"


def run_cli(args, env=None, timeout=600, prefix=None):
    """[python, -m, plantimg.batch, *args] 를 저장소에서 돌립니다. 돌려주는 값: (종료 코드, 표준 출력 글)."""
    cmd = [sys.executable] + (list(prefix) if prefix else ["-m", "plantimg.batch"]) + [str(a) for a in args]
    p = subprocess.run(cmd, cwd=ROOT, env=cli_env(env), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                       timeout=timeout)
    return p.returncode, p.stdout.decode("utf-8", errors="replace")


def only_folder(out):
    """--out 아래의 결과 폴더 하나(둘 이상이거나 없으면 AssertionError)."""
    names = sorted(os.listdir(out)) if os.path.isdir(out) else []
    assert len(names) == 1, names
    return os.path.join(out, names[0])


def read_csv_rows(path):
    with open(path, "rb") as f:
        data = f.read()
    assert data.startswith(b"\xef\xbb\xbf")
    return list(csv.reader(io.StringIO(data.decode("utf-8-sig"), newline=""))), data


def read_json(folder):
    with open(os.path.join(folder, "분석조건.json"), encoding="utf-8") as f:
        return json.load(f)


def tree_state(folder):
    """폴더 안(하위 폴더까지)의 (상대 경로, 크기, mtime_ns) 목록."""
    out = []
    for root, dirs, files in os.walk(folder):
        dirs.sort()
        for name in sorted(files) + [d + os.sep for d in dirs]:
            path = os.path.join(root, name.rstrip(os.sep))
            st = os.stat(path)
            out.append((os.path.relpath(path, folder), st.st_size if os.path.isfile(path) else 0, st.st_mtime_ns))
    return out


# -- 재현성 견줌(설계 4.4) ---------------------------------------------------------

def read_book(path):
    from openpyxl import load_workbook
    wb = load_workbook(path)
    return [[list(r) for r in ws.iter_rows(values_only=True)] for ws in wb.worksheets]


def strip_json(d):
    out = {k: copy.deepcopy(v) for k, v in d.items() if k not in VOLATILE_JSON_TOP}
    out["output"] = dict(d["output"])
    out["output"].pop("folder_name", None)
    out["output"]["files"] = [f for f in d["output"].get("files", []) if f != FAILURE_FILE]
    images = []
    for im in d["images"]:
        im = {k: copy.deepcopy(v) for k, v in im.items() if k not in VOLATILE_JSON_IMAGE}
        cond = dict(im["conditions"])
        cond.pop("versions", None)
        im["conditions"] = cond
        images.append(im)
    out["images"] = images
    return out


def _drop_rows(rows, names, col):
    return [r for r in rows if not (r and r[col] in names)]


def compare_results(a, b, drop_names=()):
    """결과 폴더 a 와 b 가 재현성의 뜻 1~6 을 만족하는지 봅니다(모두 ==). drop_names 는 a 에서 뺄 사진 이름
    (SHA 가 달라 b 에서 실패한 사진). 다르면 AssertionError."""
    drop = set(drop_names)
    rows_a, bytes_a = read_csv_rows(os.path.join(a, "개체별_결과.csv"))
    rows_b, bytes_b = read_csv_rows(os.path.join(b, "개체별_결과.csv"))
    if not drop:
        assert bytes_a == bytes_b, "개체별_결과.csv 바이트가 다릅니다"
    else:
        col = rows_a[0].index("영상 이름") if "영상 이름" in rows_a[0] else 0
        assert [rows_a[0]] + _drop_rows(rows_a[1:], drop, col) == rows_b
    for book in ("개체별_결과.xlsx", "개체별_결과_서식.xlsx"):
        sa, sb = read_book(os.path.join(a, book)), read_book(os.path.join(b, book))
        assert len(sa) == len(sb) == 3, book
        for k in (0, 1):
            ha = sa[k]
            if drop:
                col = ha[0].index("영상 이름") if "영상 이름" in ha[0] else 0
                ha = [ha[0]] + _drop_rows(ha[1:], drop, col)
            assert ha == sb[k], "%s 시트 %d" % (book, k + 1)
        # 사진을 뺐으면 그 사진의 줄과 장수를 세는 '(공통)' 줄 둘도 뺍니다(설계 4.4 '나머지 사진의 행이 같다')
        counts = DROP_COUNT_ITEMS if drop else ()
        s3a = [r for r in sa[2][1:] if r[1] not in VOLATILE_SHEET3_ITEMS and r[0] not in drop and r[1] not in counts]
        s3b = [r for r in sb[2][1:] if r[1] not in VOLATILE_SHEET3_ITEMS and r[1] not in counts]
        assert s3a == s3b, "%s 시트 3" % book
    ja, jb = strip_json(read_json(a)), strip_json(read_json(b))
    if drop:
        ja["images"] = [im for im in ja["images"] if im["name"] not in drop]
        for key in ("summary", "summary_sg"):
            if isinstance(ja.get(key), list):
                ja[key] = [r for r in ja[key] if not (isinstance(r, dict) and r.get("영상 이름") in drop)]
        stems = {os.path.splitext(n)[0] for n in drop}
        ja["output"]["files"] = [f for f in ja["output"]["files"]
                                 if not any(f == "QA/%s_QA.jpg" % st for st in stems)]
        ja["output"].pop("n_rows", None)
        jb["output"].pop("n_rows", None)
        for key in ("summary", "summary_sg"):
            ja.pop(key, None)
            jb.pop(key, None)
    assert ja == jb, _json_diff(ja, jb)
    from plantimg.api import read_image
    qa_a = sorted(os.listdir(os.path.join(a, "QA")))
    qa_b = sorted(os.listdir(os.path.join(b, "QA")))
    if drop:
        stems = {os.path.splitext(n)[0] for n in drop}
        qa_a = [n for n in qa_a if n[:-len("_QA.jpg")] not in stems]
    assert qa_a == qa_b
    for name in qa_b:
        assert (read_image(os.path.join(a, "QA", name)) == read_image(os.path.join(b, "QA", name))).all(), name
    ra, rb = os.path.join(a, "영역"), os.path.join(b, "영역")
    assert os.path.isdir(ra) == os.path.isdir(rb)
    if os.path.isdir(ra):
        na, nb = sorted(os.listdir(ra)), sorted(os.listdir(rb))
        assert na == nb
        for name in na:
            with open(os.path.join(ra, name), encoding="utf-8") as f:
                da = {k: v for k, v in json.load(f).items() if k not in VOLATILE_REGION_KEYS}
            with open(os.path.join(rb, name), encoding="utf-8") as f:
                db = {k: v for k, v in json.load(f).items() if k not in VOLATILE_REGION_KEYS}
            assert da == db, name


def _json_diff(a, b, path=""):
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(set(a) | set(b), key=str):
            if k not in a or k not in b:
                return "%s.%s 한쪽에만 있음" % (path, k)
            if a[k] != b[k]:
                return _json_diff(a[k], b[k], "%s.%s" % (path, k))
    if isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            return "%s 길이 %d != %d" % (path, len(a), len(b))
        for i, (x, y) in enumerate(zip(a, b)):
            if x != y:
                return _json_diff(x, y, "%s[%d]" % (path, i))
    return "%s: %r != %r" % (path, a, b)


# -- 세션 손님 ---------------------------------------------------------------------

def client(tmp_path, name="결과", regions="영역", mine="내 레시피", recipe=None, jobs=None, memory_probe=None):
    """Session(part_recipes=True, regions_dir=tmp/영역, my_recipes_dir=tmp/내 레시피) 와 Flask 손님(test_app_api.Api)."""
    from test_app_api import COOKIE, PORT, TOKEN, Api

    from plantimg.app.server import create_app
    from plantimg.app.session import Session
    kw = {"jobs": jobs} if jobs is not None else {}
    session = Session(recipe=recipe, results_dir=os.path.join(str(tmp_path), name),
                      app_info={"program": "plantimg", "version": "시험"},
                      memory_probe=memory_probe if memory_probe is not None else (lambda: None),
                      my_recipes_dir=os.path.join(str(tmp_path), mine) if mine else None, part_recipes=True,
                      regions_dir=os.path.join(str(tmp_path), regions) if regions else None, **kw)
    app = create_app(token=TOKEN, cookie=COOKIE, port=PORT, session=session, reveal=None, dialog_runner=None,
                     dialog_platform="linux", run_id="시험")
    return Api(app)


def ok(resp, status=200):
    assert resp.status_code == status, (resp.status_code, resp.get_json())
    return resp.get_json()


def put_recipe(api, recipe, image_id):
    return ok(api.put("/api/recipe", {"recipe": recipe, "image_id": image_id, "base_version": api.version(image_id)}))


def pick(api, image_id, points, order):
    for name in order:
        x, y = points[name]
        ok(api.post("/api/images/%s/samples" % image_id,
                    {"action": "add_point", "category": name, "x": x, "y": y, "base_version": api.version(image_id)}))


def regions_req(api, image_id, action, **body):
    body = dict(body, action=action, base_version=api.version(image_id))
    return api.post("/api/images/%s/regions" % image_id, body)


def export(api, body=None):
    """화면 내보내기(POST /api/export) → 결과 dict."""
    return api.done(api.post("/api/export", body or {}))
