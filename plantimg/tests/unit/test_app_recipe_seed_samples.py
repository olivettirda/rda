"""Phase 11 새 내장 레시피 '종자 형태(표본색)'(seed_shape_samples, 결정 P11-C)를 화면 서버로 쓰는 시험(합성 장면만).

화면 단추([표본 자동 찍기])는 다음 단계가 더합니다. 여기서는 지금 있는 API(레시피 고르기, 표본 점 찍기, 분석, 내보내기)로
- 결과표 열이 '종자 형태'와 같은지(색 범주·평균 색 열 없음, SG 여섯 열은 맨 끝),
- 두 레시피를 섞어 내보낼 때 어떻게 되는지
를 봅니다. 표본 점은 엔진의 자동 제안(suggest_samples)이 고른 점을 손으로 찍듯 하나씩 넣습니다.
"""

import csv
import io
import json
import os

import pytest

from plantimg.api import write_image
from plantimg.segment import suggest_samples
from tests.unit import suggest_scenes as S
from tests.unit.p5_helpers import make_client, put_recipe, samples_req

DPI = 100                      # 장면은 A4 200 dpi 의 절반 크기


def _csv(folder, name="개체별_결과.csv"):
    with open(os.path.join(folder, name), "rb") as f:
        data = f.read()
    assert data.startswith(b"\xef\xbb\xbf")
    return list(csv.reader(io.StringIO(data.decode("utf-8-sig"), newline="")))


def _sheet_heads(folder):
    import openpyxl
    wb = openpyxl.load_workbook(os.path.join(folder, "개체별_결과.xlsx"), read_only=True)
    try:
        return [[c.value for c in next(ws.iter_rows(max_row=1))] for ws in wb.worksheets]
    finally:
        wb.close()


def _json(folder):
    with open(os.path.join(folder, "분석조건.json"), encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture(scope="module")
def photos(tmp_path_factory):
    base = tmp_path_factory.mktemp("장면")
    out = {}
    for name, scene in (("회색 종이 (1).tif", S.gray_margin(12)), ("회색 종이 (2).tif", S.gray_margin(20))):
        path = str(base / name)
        write_image(path, scene["rgb"], dpi=DPI)
        out[name] = (path, scene)
    return out


def _open_with(api, path, recipe):
    (pid,) = api.open(path)
    assert put_recipe(api, recipe, pid).status_code == 200
    api.load(pid)
    return pid


def _pick_suggested(api, pid, scene):
    r = suggest_samples(scene["rgb"])
    assert r["ok"], r["reason"]
    for p in r["points"]:
        resp = samples_req(api, pid, "add_point", category=p["category"], x=p["x"], y=p["y"])
        assert resp.status_code == 200, resp.get_json()
    return r


def _export(api):
    return api.done(api.post("/api/export", {}))


def test_표본색_종자_형태의_결과표_열은_종자_형태와_같다(tmp_path, photos):
    path, scene = photos["회색 종이 (1).tif"]
    api = make_client(tmp_path, name="표본색")
    try:
        pid = _open_with(api, path, "seed_shape_samples")
        r = _pick_suggested(api, pid, scene)
        api.analyze(pid)
        res = api.result(pid)
        assert len(res["rows"]) >= scene["n_grains"]
        samples_folder = _export(api)["folder"]
    finally:
        api.session.close()
    api = make_client(tmp_path, name="자동")
    try:
        pid = _open_with(api, path, "seed_shape")
        api.analyze(pid)
        auto_folder = _export(api)["folder"]
    finally:
        api.session.close()
    a, b = _csv(samples_folder), _csv(auto_folder)
    assert a[0] == b[0]                                          # 개체별 결과표 열 이름이 같음
    assert all("_SG" in h for h in a[0][-6:]) and not [h for h in a[0][:-6] if "_SG" in h]   # SG 여섯 열은 맨 끝
    assert not [h for h in a[0] if "L*" in h or "비율" in h or "%" in h]
    assert _sheet_heads(samples_folder)[:2] == _sheet_heads(auto_folder)[:2]      # 개체별 값·영상별 요약 시트 열
    d = _json(samples_folder)
    assert d["recipe"]["file"]["id"] == "seed_shape_samples"
    assert d["recipe"]["file"]["name"] == "종자 형태(표본색)"
    (img,) = d["images"]
    got = {c["name"]: [(p["x"], p["y"], p["rgb"]) for p in c["points"]] for c in img["samples"]}
    want = {"배경": [], "낟알": []}
    for p in r["points"]:
        want[p["category"]].append((p["x"], p["y"], p["rgb"]))
    assert got == want                                           # 찍은 점이 분석 조건에 그대로 남음
    # 자동 제안 기록 키는 화면 단계가 붙입니다. 지금 API 로 찍은 점에는 없습니다(기능을 쓸 때만).
    assert "origin" not in json.dumps(img["samples"], ensure_ascii=False)


def test_두_레시피를_섞어_내보내면_여러_레시피이고_열은_종자_형태와_같다(tmp_path, photos):
    (p1, s1), (p2, _s2) = photos["회색 종이 (1).tif"], photos["회색 종이 (2).tif"]
    api = make_client(tmp_path, name="섞음")
    try:
        a = _open_with(api, p1, "seed_shape_samples")
        _pick_suggested(api, a, s1)
        api.analyze(a)
        b = _open_with(api, p2, "seed_shape")
        api.analyze(b)
        out = _export(api)
        folder = out["folder"]
    finally:
        api.session.close()
    assert out["recipes"] == [{"id": "seed_shape_samples", "name": "종자 형태(표본색)", "count": 1},
                              {"id": "seed_shape", "name": "종자 형태", "count": 1}]       # 처음 나온 차례
    assert "여러_레시피" in out["folder_name"]
    api = make_client(tmp_path, name="자동 하나")
    try:
        b = _open_with(api, p2, "seed_shape")
        api.analyze(b)
        one = _export(api)["folder"]
    finally:
        api.session.close()
    rows = _csv(folder)
    assert rows[0] == _csv(one)[0]                              # 섞어도 열은 '종자 형태'와 같음(빈 열 없음)
    names = {r[0] for r in rows[1:]}
    assert names == {"회색 종이 (1).tif", "회색 종이 (2).tif"}
    assert _sheet_heads(folder)[:2] == _sheet_heads(one)[:2]
    d = _json(folder)
    by_name = {im["name"]: im for im in d["images"]}
    assert by_name["회색 종이 (1).tif"]["samples"] and not by_name["회색 종이 (2).tif"].get("samples")
