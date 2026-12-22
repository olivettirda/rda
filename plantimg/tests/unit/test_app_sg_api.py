"""SG 화면 단계 A(서버·API, 2026-12-10): 화면 API 의 SG 값·정의, 까락·지경 제거 설정, 내보내기의 정의.

화면 서버(plantimg.app.server·session)를 Flask 시험 손님(tests/unit/test_app_api.Api)으로 부릅니다.

장면(모두 합성. 실제 사진이 아닙니다)
- '정조 선': tests/unit/export_sg_scenes.paddy_with_line(까락 달린 낟알 등 + 1 px 굵기 가로 선 121 px). PNG 에
  600 dpi(pHYs 23622 px/m)를 적습니다. 선은 ImageJ 정의로는 잴 수 있지만 SG 다각형 넓이가 0 이라 SG 값이 NaN 입니다.
- '잎': tools/phase3_qa.make_leaf_scan(엔진 레시피 '잎'. SG 값을 재지 않음).
- '작은 원': 200 × 200 검은 바탕에 밝은 원 하나(설정 받기 시험을 빨리 돌리려고 씀).

기대값의 출처
- SG 값과 선: 이 시험 안에서 plantimg.pipeline.analyze_image 를 같은 사진·같은 축척(결과의 scale.mm_per_px)·같은
  설정으로 불러 낸 sg_rows 그대로(float 를 == 로, NaN 은 null). 선은 sg_rows 의 'SG_draw' 그대로.
- 기존 응답의 키와 기존 16열: 바탕 커밋 6df0a10 의 코드로 같은 장면을 돌려 얻은 목록을 아래 BASE_* 에 적었습니다
  (2026-12-10, git archive 로 꺼낸 바탕 사본에서 Python 3.13 으로 확인).
- 오류 코드와 글: SG 화면 단계 지시(S-1 '잘못된 값은 칸 아래 오류 글', S-5 '모르는 값은 존댓말 오류'). 글은 이 시험
  안에 따로 적었습니다(구현의 상수를 쓰지 않음).
- 까락·지경 제거의 지우는 폭: 엔진 분석 조건(conditions['objects'])의 값. 분석 전 보기는 같은 설정·축척으로 분석한
  결과의 조건과 같아야 합니다.
- 내보내기: 'SG' 로 내보내면 분석조건.json 의 기본 정의가 SG 이고 QA 그림이 Feret 내보내기와 다르며(계측 선), 결과표
  CSV 는 바이트까지 같습니다(plantimg.export: SG 열은 정의와 상관없이 맨 끝. PHASE4_PLAN 336행).
"""

import json
import math
import os

import numpy as np
import pytest

from plantimg.api import read_image, write_image
from plantimg.app.server import create_app
from plantimg.app.session import Session
from plantimg.pipeline import analyze_image
from plantimg.recipes import load_recipe

from . import export_sg_scenes as E
from .test_app_api import COOKIE, PORT, TOKEN, Api, assert_error, load_tool

PPM = 23622                                  # 600 dpi 를 미터당 픽셀로 반올림한 값(pHYs)
MM_FILE = 1000.0 / PPM
SG_KEYS = ["SG_L", "SG_W", "SG_LWR", "SG_AS", "SG_PL", "SG_CS"]
LINE_LABEL_AREA_PX = 121                     # export_sg_scenes.LINE_COLS 의 길이(1 px 굵기 선의 픽셀 수)

# 바탕 커밋 6df0a10 의 응답 키(위 '기대값의 출처')
BASE_RECIPE_KEYS = {"default_method", "default_min_area_mm2", "defaults", "definition", "definitions", "engine_recipe",
                    "id", "methods", "name", "setting_keys", "settings"}
BASE_INFO_KEYS = {"analyzed", "busy", "current", "error", "folder", "height", "history", "id", "levels", "loaded",
                  "min_area", "name", "path", "pending_job", "read_notes", "resolution_error", "scale",
                  "scale_warnings", "settings", "sha256", "size_bytes", "status", "tile_size", "tile_version", "version",
                  "warnings", "width"}
BASE_SCALE_KEYS = {"history", "image_id", "job_id", "min_area", "scale", "status", "version", "warnings"}
BASE_RESULT_KEYS = {"analysis_id", "analyzed_at", "auto_excluded", "columns", "counts", "definition", "definitions",
                    "height", "history", "image_id", "min_area", "rows", "scale", "settings", "status", "summary",
                    "threshold", "unit", "version", "warnings", "width"}
BASE_ROW_KEYS = {"anchor", "area_px", "bbox", "flags", "label", "mark", "user_excluded", "values"}
BASE_SUMMARY_KEYS = {"absorbed_objects", "auto_excluded", "definition", "excluded_edge", "excluded_small", "means", "n",
                     "n_measured", "n_user_excluded", "released_kept", "unit", "user_excluded"}
BASE_EDIT_KEYS = {"changed", "done_text", "history", "image_id", "scale", "status", "summary", "user_excluded",
                  "version"}
# Phase 10 재수정 2차(2026-12-22, 독립 재확인 R-01): 뺄 물체 후보 알림('odd_shape_objects'·'short_pieces')이 있는 결과의
# 편집 답(빼기·되살리기·되돌리기·다시 하기)에는 지금 뺀 물체로 다시 센 그 알림 'mark_warnings' 가 붙습니다. 그 알림이 없는
# 결과의 답은 예전 키 그대로입니다(Phase 6 의 parts 키와 같은 꼴). docs/DECISIONS.md 2026-12-22 Phase 10 재수정 2차 표.
MARK_WARNING_CODES = ("odd_shape_objects", "short_pieces")


def edit_keys(result):
    """그 결과(/result 본문)의 편집 답에 있어야 할 키."""
    marks = any(w["code"] in MARK_WARNING_CODES for w in result["warnings"])
    return BASE_EDIT_KEYS | ({"mark_warnings"} if marks else set())
BASE_EXPORT_RESP_KEYS = {"image_ids", "job_id", "left_out"}
BASE_EXPORT_KEYS = {"export_id", "exported_at", "files", "folder", "folder_name", "image_ids", "images", "left_out",
                    "n_rows"}
BASE_COLUMN_KEYS = ["digits", "engine_key", "file_name", "group", "imagej", "key", "kind", "name", "ratio_of", "role",
                    "unit"]
# 기존 16열: (key, name, unit, imagej, digits, group, role, kind, file_name, engine_key, ratio_of). {L}·{A} 는 단위.
_BASE_COLUMNS = [
    ("Area", "면적", "{A2}", "Area", None, None, None, "area", "면적_{A}(Area)", "Area", None),
    ("Feret", "최대 지름", "{L}", "Feret", 3, "Feret", "length", "length", "최대지름_Feret_{L}(Feret)", "Feret", None),
    ("MinFeret", "최소 지름", "{L}", "MinFeret", 3, "Feret", "width", "length", "최소지름_Feret_{L}(MinFeret)",
     "MinFeret", None),
    ("AR_Feret", "장폭비", "", None, 3, "Feret", "ratio", "ratio", "장폭비_Feret", None, ["Feret", "MinFeret"]),
    ("Major", "장축", "{L}", "Major", 3, "타원", "length", "length", "장축_타원_{L}(Major)", "Major", None),
    ("Minor", "단축", "{L}", "Minor", 3, "타원", "width", "length", "단축_타원_{L}(Minor)", "Minor", None),
    ("AR", "장폭비", "", "AR", 3, "타원", "ratio", "ratio", "장폭비_타원(AR)", "AR", None),
    ("RectL", "긴 변", "{L}", None, 3, "사각형", "length", "length", "긴변_사각형_{L}", "RectL", None),
    ("RectW", "짧은 변", "{L}", None, 3, "사각형", "width", "length", "짧은변_사각형_{L}", "RectW", None),
    ("AR_Rect", "장폭비", "", None, 3, "사각형", "ratio", "ratio", "장폭비_사각형", None, ["RectL", "RectW"]),
    ("Perim.", "둘레", "{L}", "Perim.", 3, None, None, "length", "둘레_{L}(Perim.)", "Perim.", None),
    ("Circ.", "원형도", "", "Circ.", 3, None, None, "ratio", "원형도(Circ.)", "Circ.", None),
    ("Solidity", "충실도", "", "Solidity", 3, None, None, "ratio", "충실도(Solidity)", "Solidity", None),
    ("Round", "둥글기", "", "Round", 3, None, None, "ratio", "둥글기(Round)", "Round", None),
    ("X", "무게중심 X", "{L}", "X", 3, None, None, "length", "무게중심X_{L}(X)", "X", None),
    ("Y", "무게중심 Y", "{L}", "Y", 3, None, None, "length", "무게중심Y_{L}(Y)", "Y", None),
]
# 더한 SG 여섯 열(시트 1 의 SG 열 순서. 사용자 결정 2026-12-10 질문 B, 지시 S-6):
# (key, name, kind, role, replaces, file_name 틀)
SG_COLUMNS = [
    ("SG_L", "길이", "length", "length", None, "길이_SG_{L}"),
    ("SG_W", "폭", "length", "width", None, "폭_SG_{L}"),
    ("SG_LWR", "장폭비", "ratio", "ratio", None, "장폭비_SG"),
    ("SG_AS", "면적", "area", None, "Area", "면적_SG_{A}"),
    ("SG_PL", "둘레", "length", None, "Perim.", "둘레_SG_{L}"),
    ("SG_CS", "원형도", "ratio", None, "Circ.", "원형도_SG"),
]
UNITS = {"mm": {"L": "mm", "A": "mm2", "A2": "mm²"}, "px": {"L": "px", "A": "px2", "A2": "px²"}}

# 오류 글(지시 S-1·S-5. 존댓말, 무엇 + 할 일)
BAD_THIN = ("까락·지경 제거 세기 값이 맞지 않습니다.", "0부터 15까지의 정수를 넣어 주십시오.")
BAD_THIN_KERNEL = ("까락·지경 제거 모양 값이 맞지 않습니다.", "원형이나 정사각형을 골라 주십시오.")
BAD_DEFINITION = ("모르는 길이·폭 정의입니다.", "화면을 새로 고쳐 주십시오.")


def base_columns(unit):
    u = UNITS[unit]
    out = []
    for key, name, cunit, imagej, digits, group, role, kind, file_name, engine_key, ratio_of in _BASE_COLUMNS:
        if digits is None:                                   # 면적: px 이면 0 자리, mm 이면 3 자리
            digits = 0 if unit == "px" else 3
        out.append({"key": key, "name": name, "unit": cunit.format(**u), "imagej": imagej, "digits": digits,
                    "group": group, "role": role, "kind": kind, "file_name": file_name.format(**u),
                    "engine_key": engine_key, "ratio_of": ratio_of})
    return out


# ---------------------------------------------------------------------------
# 장면과 손님
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def scene(tmp_path_factory):
    tool = load_tool()
    base = str(tmp_path_factory.mktemp("SG 화면 API 시험"))
    src = os.path.join(base, "원본 사진 (합성)")
    os.makedirs(src)
    paddy = E.T.to_rgb(E.paddy_with_line())
    path = os.path.join(src, "정조 선.png")
    write_image(path, paddy)
    tool._add_png_dpi(path, 600)
    leaf_rgb = tool.make_leaf_scan()[0]
    leaf = os.path.join(src, "잎 스캔.png")
    write_image(leaf, leaf_rgb)
    tool._add_png_dpi(leaf, 600)
    yy, xx = np.mgrid[0:200, 0:200]
    small_rgb = np.zeros((200, 200, 3), dtype=np.uint8)
    small_rgb[(yy - 100) ** 2 + (xx - 100) ** 2 <= 40 ** 2] = (196, 160, 104)
    small = os.path.join(src, "작은 원.png")
    write_image(small, small_rgb)
    return {"path": path, "rgb": read_image(path), "leaf": leaf, "leaf_rgb": read_image(leaf), "small": small,
            "src": src}


def make_client(tmp_path, recipe=None, name="결과"):
    session = Session(recipe=recipe, results_dir=os.path.join(str(tmp_path), name),
                      app_info={"program": "plantimg", "version": "시험"}, memory_probe=lambda: None)
    app = create_app(token=TOKEN, cookie=COOKIE, port=PORT, session=session, reveal=None, dialog_runner=None,
                     dialog_platform="linux", run_id="시험")
    return Api(app)


@pytest.fixture
def client(tmp_path):
    c = make_client(tmp_path)
    yield c
    c.session.close()


def analyzed(client, path, **body):
    """사진을 열어 준비하고 분석합니다. 돌려주는 값: (사진 번호, /result 본문)."""
    (pid,) = client.open(path)
    client.load(pid)
    client.analyze(pid, **body)
    return pid, client.result(pid)


def direct(rgb, res, settings=None, recipe="종자"):
    """같은 사진·축척·방법·설정으로 엔진을 바로 부른 결과(기대값)."""
    return analyze_image(rgb, auto={"method": res["threshold"]["method"]}, mm_per_px=res["scale"]["mm_per_px"],
                         recipe=recipe, settings=dict(settings or {}))


def same_value(got, want):
    """화면 값(JSON 을 거친 값)이 엔진 값과 같은지: 유한하면 float 로 == 이고, NaN·무한대면 null 이어야 합니다."""
    want = float(want)
    if not math.isfinite(want):
        return got is None
    return type(got) is float and got == want


def canon(x):
    """비교용: 실수는 float.hex(NaN 은 'nan'), 튜플은 목록으로."""
    if isinstance(x, dict):
        return {k: canon(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [canon(v) for v in x]
    if isinstance(x, (float, np.floating)):
        return "nan" if math.isnan(x) else float(x).hex()
    if isinstance(x, np.integer):
        return int(x)
    return x


def as_json(x):
    return json.loads(json.dumps(x))


# ---------------------------------------------------------------------------
# 레시피 보기와 결과의 SG 값
# ---------------------------------------------------------------------------

def test_레시피_보기에_SG_정의와_까락_설정이_더해진다(client):
    rec = client.get("/api/state").get_json()["recipe"]
    assert set(rec) == BASE_RECIPE_KEYS | {"sg", "thin_limits"}
    assert rec["definitions"] == ["Feret", "타원", "사각형", "SG"]
    assert rec["definition"] == "Feret"                               # 먼저 보이는 정의는 Feret 그대로(추천 13)
    assert rec["sg"] is True and rec["engine_recipe"] == "종자"
    assert rec["setting_keys"][-2:] == ["thin_iterations", "thin_kernel"]
    assert rec["defaults"]["thin_iterations"] == 0 and rec["defaults"]["thin_kernel"] == "disk"
    assert rec["thin_limits"] == {"min": 0, "max": 15, "kernels": ["disk", "rect"], "default_kernel": "disk"}


@pytest.mark.parametrize("unit", ["mm", "px"])
def test_결과의_SG_값과_선은_엔진_sg_rows_그대로(tmp_path, scene, unit):
    c = make_client(tmp_path)
    try:
        (pid,) = c.open(scene["path"])
        c.load(pid)
        if unit == "px":
            c.put("/api/images/%s/scale" % pid, {"method": "none", "base_version": c.version(pid)})
        c.analyze(pid)
        res = c.result(pid)
        assert res["unit"] == unit
        if unit == "mm":
            assert res["scale"]["mm_per_px"] == pytest.approx(MM_FILE, rel=1e-12)
        else:
            assert res["scale"]["mm_per_px"] is None
        want = direct(scene["rgb"], res)
        assert want["sg_rows"] is not None and len(want["sg_rows"]) == len(want["rows"]) == len(res["rows"])
        # 정의와 열
        assert res["sg_measured"] is True
        assert res["definitions"] == ["Feret", "타원", "사각형", "SG"] and res["definition"] == "Feret"
        cols = res["columns"]
        assert cols[:16] == base_columns(unit)                        # 기존 16열은 key·순서·값 그대로
        assert [c_["key"] for c_ in cols[16:]] == SG_KEYS
        u = UNITS[unit]
        for col, (key, name, kind, role, replaces, file_name) in zip(cols[16:], SG_COLUMNS, strict=True):
            assert col["group"] == "SG" and col["source"] == "sg" and col["imagej"] is None
            assert (col["name"], col["kind"], col["role"], col["replaces"]) == (name, kind, role, replaces)
            assert col["file_name"] == file_name.format(**u) and col["engine_key"] == key and col["ratio_of"] is None
            assert col["unit"] == {"length": u["L"], "area": u["A2"], "ratio": ""}[kind]
            assert col["digits"] == (1 if (kind == "area" and unit == "px") else 3)
        # 값: 기존 열은 엔진 rows, SG 열은 sg_rows 그대로(NaN 은 null). 선은 SG_draw 그대로.
        nan_labels = []
        for row, r, s in zip(res["rows"], want["rows"], want["sg_rows"], strict=True):
            assert row["label"] == r["Label"] == s["label"]
            for key in ("Area", "Feret", "MinFeret", "Major", "Minor", "AR", "RectL", "RectW", "Perim.", "Circ.",
                        "Solidity", "Round", "X", "Y"):
                assert same_value(row["values"][key], r[key]), (row["label"], key)
            for key in SG_KEYS:
                assert same_value(row["values"][key], s[key]), (row["label"], key)
            if s["SG_draw"] is None:
                assert row["sg_lines"] is None
                nan_labels.append(row["label"])
            else:
                assert row["sg_lines"] == as_json(s["SG_draw"])
                assert set(row["sg_lines"]) >= {"L", "W"}
            assert set(row) == BASE_ROW_KEYS | {"sg_lines"}
        # 1 px 굵기 선 하나만 SG 로 잴 수 없습니다(ImageJ 값은 있음)
        assert len(nan_labels) == 1
        (line,) = [row for row in res["rows"] if row["label"] == nan_labels[0]]
        assert all(line["values"][k] is None for k in SG_KEYS)
        assert line["values"]["Area"] is not None and line["area_px"] == LINE_LABEL_AREA_PX
        # px 단위의 SG 면적은 0.5 px² 단위(윤곽 다각형 넓이)라서 자릿수 1 로 그대로 보입니다
        if unit == "px":
            areas = [row["values"]["SG_AS"] for row in res["rows"] if row["values"]["SG_AS"] is not None]
            assert all((2 * a).is_integer() for a in areas) and any(not a.is_integer() for a in areas)
        assert set(res) == BASE_RESULT_KEYS | {"sg_measured", "thin"}
        assert set(res["summary"]) == BASE_SUMMARY_KEYS
    finally:
        c.session.close()


def test_요약_평균에_SG_값이_있고_뺀_물체를_빼고_센다(client, scene):
    pid, res = analyzed(client, scene["path"])
    want = direct(scene["rgb"], res)

    def means(excluded):
        out = {}
        for key in SG_KEYS:
            vals = [float(s[key]) for s in want["sg_rows"] if s["label"] not in excluded and math.isfinite(s[key])]
            out[key] = math.fsum(vals) / len(vals)
        return out

    got = res["summary"]["means"]
    assert list(got)[:16] == [c[0] for c in _BASE_COLUMNS] and list(got)[16:] == SG_KEYS
    for key, value in means(set()).items():
        assert got[key] == value, key
    area = [float(r["Area"]) for r in want["rows"]]
    assert got["Area"] == math.fsum(area) / len(area)
    # 빼면 요약(편집 응답과 /result)이 남은 물체로 다시 셉니다
    r = client.edit(pid, "exclude", [1, 3])
    assert r.status_code == 200
    body = r.get_json()
    assert set(body) == edit_keys(res)
    for summary in (body["summary"], client.result(pid)["summary"]):
        assert summary["n"] == len(want["rows"]) - 2 and summary["definition"] == "Feret"
        for key, value in means({1, 3}).items():
            assert summary["means"][key] == value, key


def test_SG_값이_없는_잎_레시피에는_SG_가_없다(tmp_path, scene):
    recipe = dict(load_recipe(), engine_recipe="잎", name="잎 형태")
    c = make_client(tmp_path, recipe=recipe)
    try:
        rec = c.get("/api/state").get_json()["recipe"]
        assert rec["definitions"] == ["Feret", "타원", "사각형"] and rec["definition"] == "Feret"
        assert rec["sg"] is False
        pid, res = analyzed(c, scene["leaf"])
        want = direct(scene["leaf_rgb"], res, recipe="잎")
        assert want["sg_rows"] is None and len(res["rows"]) == len(want["rows"]) > 0
        assert res["sg_measured"] is False
        assert res["definitions"] == ["Feret", "타원", "사각형"] and res["definition"] == "Feret"
        assert res["columns"] == base_columns("mm")
        assert all(set(row["values"]) == {col[0] for col in _BASE_COLUMNS} for row in res["rows"])
        assert all(row["sg_lines"] is None for row in res["rows"])
        assert not any(k.startswith("SG_") for k in res["summary"]["means"])
        # 화면이 'SG' 를 보낸다 해도 SG 값이 없으면 레시피 기본 정의로 내보냅니다(QA 그림에 선 없음)
        out = c.done(c.post("/api/export", {"definition": "SG"}))
        assert out["definition"] == "Feret" and out["qa_lines"] is False
        with open(os.path.join(out["folder"], "분석조건.json"), encoding="utf-8") as f:
            record = json.load(f)
        assert record["recipe"]["definition"] == "Feret" and record["output"]["sg_columns"] is False
    finally:
        c.session.close()


# ---------------------------------------------------------------------------
# 까락·지경 제거 설정(thin_iterations, thin_kernel)
# ---------------------------------------------------------------------------

def test_세기는_정수_0부터_15까지_받는다(client, scene):
    """세기마다 지금 판 번호를 새로 읽어 보내고 그 분석이 끝나기를 기다립니다. 예전에는 같은 판 번호로 16번을 잇달아
    보냈는데, 요청 사이에 시험 쪽이 조금만 늦어도(부하가 큰 PC) 앞 분석이 끝나 판 번호가 올라 다음 요청이 409
    version_conflict 가 되었습니다(검증 VT-01, SG 화면 재수정). 이제 판 번호 경쟁과 상관없이 범위만 봅니다."""
    (pid,) = client.open(scene["small"])
    client.load(pid)
    for n in range(16):
        r = client.post("/api/images/%s/analyze" % pid, {"settings": {"thin_iterations": n},
                                                         "base_version": client.version(pid)})
        assert r.status_code == 202, (n, r.get_json())
        assert client.job(r.get_json()["job_id"])["status"] == "done", n
        res = client.result(pid)
        assert res["settings"]["given"] == {"thin_iterations": n}, n
        assert res["settings"]["resolved"]["thin_iterations"] == n and res["settings"]["resolved"]["thin_kernel"] == "disk"
        assert res["thin"]["iterations"] == n, n
        assert res["thin"]["removed_width_px"] == (2 * n + 1 if n else None), n


@pytest.mark.parametrize("value", [-1, 16, 100, 4.5, 4.0, 0.0, True, False, "4", "", None, [4], {"n": 4}])
def test_세기의_잘못된_값은_bad_thin_으로_거절한다(client, scene, value):
    (pid,) = client.open(scene["small"])
    before = client.info(pid)
    r = client.post("/api/images/%s/analyze" % pid, {"settings": {"thin_iterations": value},
                                                     "base_version": before["version"]})
    err = assert_error(r, 400, "bad_thin")["error"]
    assert (err["message"], err["advice"]) == BAD_THIN
    after = client.info(pid)
    assert after["version"] == before["version"] and after["busy"] is False and after["pending_job"] is None
    assert after["settings"] == before["settings"]


@pytest.mark.parametrize("value", ["rect", "disk"])
def test_모양은_rect_와_disk_를_받는다(client, scene, value):
    (pid,) = client.open(scene["small"])
    client.load(pid)
    client.analyze(pid, settings={"thin_kernel": value, "thin_iterations": 2})
    res = client.result(pid)
    assert res["settings"]["resolved"]["thin_kernel"] == value and res["thin"]["kernel"] == value
    assert res["settings"]["given"] == {"thin_kernel": value, "thin_iterations": 2}


@pytest.mark.parametrize("value", ["square", "Disk", "RECT", "원형", "", None, 1, True, ["disk"]])
def test_모양의_잘못된_값은_bad_thin_kernel_로_거절한다(client, scene, value):
    (pid,) = client.open(scene["small"])
    before = client.info(pid)
    r = client.post("/api/images/%s/analyze" % pid, {"settings": {"thin_kernel": value},
                                                     "base_version": before["version"]})
    err = assert_error(r, 400, "bad_thin_kernel")["error"]
    assert (err["message"], err["advice"]) == BAD_THIN_KERNEL
    after = client.info(pid)
    assert after["version"] == before["version"] and after["busy"] is False
    assert after["settings"] == before["settings"]


@pytest.mark.parametrize("kernel", ["disk", "rect"])
def test_세기_4로_분석하면_엔진에_같은_설정을_준_결과와_같다(tmp_path, scene, kernel):
    c = make_client(tmp_path)
    try:
        settings = {"thin_iterations": 4, "thin_kernel": kernel}
        (pid,) = c.open(scene["path"])
        c.load(pid)
        info = c.info(pid)
        assert set(info) == BASE_INFO_KEYS | {"thin"}
        assert info["thin"] == {"iterations": 0, "kernel": "disk", "removed_width_px": None, "removed_width_mm": None}
        c.analyze(pid, settings=settings)
        res = c.result(pid)
        want = direct(scene["rgb"], res, settings)
        # 세션이 보관한 엔진 결과(rows·sg_rows)가 엔진을 바로 부른 결과와 마지막 비트까지 같습니다
        arch = c.session.images[pid].archives[c.session.images[pid].analysis]["result"]
        assert canon(arch["rows"]) == canon(want["rows"])
        assert canon(arch["sg_rows"]) == canon(want["sg_rows"])
        assert canon(arch["counts"]) == canon(want["counts"])
        for row, r, s in zip(res["rows"], want["rows"], want["sg_rows"], strict=True):
            assert row["label"] == r["Label"] == s["label"]
            assert same_value(row["values"]["Area"], r["Area"]) and same_value(row["values"]["Feret"], r["Feret"])
            assert all(same_value(row["values"][k], s[k]) for k in SG_KEYS)
            assert row["sg_lines"] == (as_json(s["SG_draw"]) if s["SG_draw"] is not None else None)
        # 지운 폭·지운 픽셀·사라진 조각은 엔진의 분석 조건과 counts 그대로입니다
        cond = want["conditions"]["objects"]
        assert res["thin"] == {"iterations": 4, "kernel": kernel, "removed_width_px": cond["thin_removed_width_px"],
                               "removed_width_mm": cond["thin_removed_width_mm"],
                               "removed_px": want["counts"]["thin_removed_px"],
                               "removed_pieces": want["counts"]["thin_removed_pieces"]}
        assert res["thin"]["removed_width_px"] == 9
        assert res["thin"]["removed_width_mm"] == 9 * res["scale"]["mm_per_px"]
        assert res["thin"]["removed_px"] > 0
        assert res["settings"]["resolved"]["thin_iterations"] == 4 and res["settings"]["resolved"]["thin_kernel"] == kernel
        # 분석 전 보기(지금 설정)는 분석한 결과의 조건과 같습니다(같은 설정·축척)
        info = c.info(pid)
        assert info["thin"] == {k: res["thin"][k] for k in ("iterations", "kernel", "removed_width_px",
                                                              "removed_width_mm")}
        # 축척을 바꾸면 응답의 보기가 새 축척의 mm 폭입니다(px 폭은 그대로)
        r = c.put("/api/images/%s/scale" % pid, {"method": "dpi", "dpi": 1200, "base_version": c.version(pid)})
        assert r.status_code == 200
        body = r.get_json()
        assert set(body) == BASE_SCALE_KEYS | {"thin"}
        assert body["thin"]["removed_width_px"] == 9
        assert body["thin"]["removed_width_mm"] == 9 * body["scale"]["mm_per_px"]
        c.job(body["job_id"])
        r = c.put("/api/images/%s/scale" % pid, {"method": "none", "base_version": c.version(pid)})
        assert r.get_json()["thin"]["removed_width_px"] == 9 and r.get_json()["thin"]["removed_width_mm"] is None
        c.job(r.get_json()["job_id"])
    finally:
        c.session.close()


def test_기본값_쓰기는_세기와_모양도_되돌린다(client, scene):
    pid, first = analyzed(client, scene["path"])
    client.analyze(pid, settings={"thin_iterations": 4, "thin_kernel": "rect", "split": True})
    changed = client.result(pid)
    assert changed["thin"]["iterations"] == 4 and changed["thin"]["kernel"] == "rect"
    client.analyze(pid, reset_settings=True)
    res = client.result(pid)
    assert res["settings"]["given"] == {}
    assert res["settings"]["resolved"]["thin_iterations"] == 0 and res["settings"]["resolved"]["thin_kernel"] == "disk"
    assert res["thin"] == {"iterations": 0, "kernel": "disk", "removed_width_px": None, "removed_width_mm": None,
                           "removed_px": 0, "removed_pieces": 0}
    assert client.info(pid)["thin"] == {"iterations": 0, "kernel": "disk", "removed_width_px": None,
                                        "removed_width_mm": None}
    assert [row["values"] for row in res["rows"]] == [row["values"] for row in first["rows"]]
    # 되돌리기 기록: 기본값 쓰기는 '다시 분석' 한 단계입니다
    assert res["history"]["undo_text"] == "다시 분석"


# ---------------------------------------------------------------------------
# 내보내기의 정의(definition)
# ---------------------------------------------------------------------------

def _read(folder, name):
    with open(os.path.join(folder, name), "rb") as f:
        return f.read()


def _record(folder):
    with open(os.path.join(folder, "분석조건.json"), encoding="utf-8") as f:
        return json.load(f)


def test_SG_를_보며_내보내면_QA_그림에_선이_들고_결과표는_같다(tmp_path, scene):
    c = make_client(tmp_path)
    try:
        pid, res = analyzed(c, scene["path"])
        outs = {}
        for name, body in (("빠짐", None), ("SG", {"definition": "SG"}), ("타원", {"definition": "타원"}),
                           ("Feret", {"definition": "Feret"}), ("null", {"definition": None})):
            r = c.post("/api/export", body)
            assert r.status_code == 202, r.get_json()
            assert set(r.get_json()) == BASE_EXPORT_RESP_KEYS | {"definition"}
            assert r.get_json()["definition"] == ("SG" if name == "SG" else "Feret")
            view = c.job(r.get_json()["job_id"])
            assert view["status"] == "done", view
            outs[name] = view["result"]
            last = c.get("/api/state").get_json()["last_export"]
            assert set(last) == BASE_EXPORT_KEYS | {"definition", "qa_lines"}
            assert (last["definition"], last["qa_lines"]) == (outs[name]["definition"], outs[name]["qa_lines"])
        for name, out in outs.items():
            assert set(out) == BASE_EXPORT_KEYS | {"definition", "qa_lines"}
            sg = name == "SG"
            assert out["definition"] == ("SG" if sg else "Feret") and out["qa_lines"] is sg
            record = _record(out["folder"])
            assert record["recipe"]["definition"] == ("SG" if sg else "Feret")
            assert record["output"]["sg_columns"] is True
        base = outs["빠짐"]
        qa_name = base["images"][0]["qa_file"]
        assert all(o["images"][0]["qa_file"] == qa_name for o in outs.values())
        # 결과표(CSV)는 정의와 상관없이 바이트까지 같습니다(열 순서는 레시피 기본 정의 Feret, SG 열은 맨 끝)
        csv = _read(base["folder"], "개체별_결과.csv")
        for out in outs.values():
            assert _read(out["folder"], "개체별_결과.csv") == csv
        # QA 그림: 'SG' 만 계측 선이 들어 다르고, 나머지(빠짐·타원·Feret·null)는 바이트까지 같습니다
        qa = _read(base["folder"], qa_name)
        for name in ("타원", "Feret", "null"):
            assert _read(outs[name]["folder"], qa_name) == qa, name
        a = read_image(os.path.join(base["folder"], qa_name))
        b = read_image(os.path.join(outs["SG"]["folder"], qa_name))
        assert a.shape == b.shape and np.any(a != b)
        # 분석 조건의 다른 줄(열 정의 등)은 정의 이름과 계측 선 안내 말고는 같습니다
        rb, rs = _record(base["folder"]), _record(outs["SG"]["folder"])
        assert rb["columns"] == rs["columns"] and rb["summary_columns"] == rs["summary_columns"]
    finally:
        c.session.close()


@pytest.mark.parametrize("value", ["sg", "XYZ", "", "feret", 5, True, ["SG"], {"d": "SG"}])
def test_내보내기의_모르는_정의는_거절한다(client, scene, value):
    pid, _ = analyzed(client, scene["small"])
    before = client.get("/api/state").get_json()
    r = client.post("/api/export", {"definition": value})
    err = assert_error(r, 400, "bad_definition")["error"]
    assert (err["message"], err["advice"]) == BAD_DEFINITION
    after = client.get("/api/state").get_json()
    assert after["last_export"] == before["last_export"] and after["busy"] is False
    assert client.session.exports == {}


def test_레시피의_기본_정의가_SG_이면_화면도_SG_가_먼저이고_내보내기도_SG(tmp_path, scene):
    """레시피 파일의 definition 이 'SG' 이면(종자 레시피만 받음) 화면에 먼저 보이는 정의가 SG 이고, 내보내기는
    화면이 다른 정의를 보고 있어도 레시피 기본 정의(SG)입니다(지시 S-5 '다른 화면 정의이면 레시피 기본 정의')."""
    c = make_client(tmp_path, recipe=dict(load_recipe(), definition="SG"))
    try:
        rec = c.get("/api/state").get_json()["recipe"]
        assert rec["definition"] == "SG" and rec["definitions"] == ["Feret", "타원", "사각형", "SG"]
        pid, res = analyzed(c, scene["path"])
        assert res["definition"] == "SG" and res["summary"]["definition"] == "SG"
        assert res["columns"][:16] == base_columns("mm")               # 열 순서는 Feret 과 같습니다
        for body in (None, {"definition": "Feret"}, {"definition": "SG"}):
            out = c.done(c.post("/api/export", body))
            assert out["definition"] == "SG" and out["qa_lines"] is True
    finally:
        c.session.close()
