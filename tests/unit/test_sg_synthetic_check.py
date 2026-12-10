"""SG 방식 합성 확인 도구(tools/sg_synthetic_check.py, 추가 명세 11장의 사진 항목을 합성 장면으로 대신함).

장면은 합성입니다. 도구를 임시 폴더에 한 번 돌려(약 4초) 만든 파일·표에 '합성'이 적혔는지, 원본 TIFF 의 dpi,
표의 값이 분석 결과와 맞는지, 돌리기 도우미가 정확한지 봅니다. 계측값 자체의 기대는 다른 시험(test_sg_*.py,
test_pipeline_thin.py)이 맡습니다.
"""

import csv
import importlib.util
import json
import math
import os

import numpy as np
import pytest

from plantimg.api import analyze_image, read_image
from plantimg.scale import read_dpi

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


TOOL = _load(os.path.join(ROOT, "tools", "sg_synthetic_check.py"), "sg_synthetic_check_tool")


@pytest.fixture(scope="module")
def made(tmp_path_factory):
    out = str(tmp_path_factory.mktemp("sg_synthetic") / "합성 확인 (결과)")
    got = TOOL.run(out)
    return out, got


def _csv(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.reader(f))


# ---------------------------------------------------------------------------
# 돌리기 도우미
# ---------------------------------------------------------------------------

def _odd_mask():
    obj = np.zeros((31, 17), bool)
    obj[3:20, 2:9] = True
    obj[20:28, 5:15] = True
    obj[1, 1] = True
    return obj


def _padded(obj, side):
    h, w = obj.shape
    canvas = np.zeros((side, side), bool)
    y0, x0 = (side - h) // 2, (side - w) // 2
    canvas[y0:y0 + h, x0:x0 + w] = obj
    return canvas


def test_돌리기_0도는_여백만_붙이고_90도_배수는_정확히_돈다():
    obj = _odd_mask()
    r0 = TOOL._rotate(obj, 0)
    side = r0.shape[0]
    assert r0.shape == (side, side) and side >= math.hypot(*obj.shape)
    canvas = _padded(obj, side)
    assert np.array_equal(r0, canvas)
    for k, angle in ((1, 90), (2, 180), (3, 270)):
        assert np.array_equal(TOOL._rotate(obj, angle), np.rot90(canvas, k)), angle


def test_돌려도_잘리지_않는다():
    obj = np.ones((40, 9), bool)
    for angle in TOOL.ANGLES:
        rot = TOOL._rotate(obj, angle)
        assert not rot[0].any() and not rot[-1].any() and not rot[:, 0].any() and not rot[:, -1].any(), angle
        assert abs(int(rot.sum()) - obj.size) <= 0.1 * obj.size, angle


def test_돌리는_각도는_0도부터_165도까지_15도_간격():
    assert TOOL.ANGLES == tuple(range(0, 166, 15)) and len(TOOL.ANGLES) == 12
    assert TOOL.STRENGTHS == (0, 2, 4, 6) and TOOL.KERNELS == ("rect", "disk") and TOOL.ROTATE_STRENGTH == 4


# ---------------------------------------------------------------------------
# 도구를 돌린 결과
# ---------------------------------------------------------------------------

def test_원본_합성_TIFF_는_600dpi_로_쓰이고_다시_읽으면_장면과_같다(made):
    out, got = made
    path = got["source"]
    assert path.startswith(out) and "합성" in path and path.lower().endswith(".tif")
    assert read_dpi(path) == (600.0, 600.0) and got["dpi"] == (600.0, 600.0)
    assert got["mm_per_px"] == pytest.approx(25.4 / 600, rel=1e-12)
    _mask, rgb, _info = TOOL.load_scene()
    assert np.array_equal(read_image(path), rgb)


def test_결과_폴더_둘에_SG_정의의_QA_그림과_결과표가_있다(made):
    out, got = made
    for key in ("base", "thin"):
        export, res = got[key]
        folder = export["folder"]
        assert os.path.dirname(folder) == os.path.join(out, TOOL.RESULT_FOLDER) and "합성" in folder
        qa = [f for f in os.listdir(os.path.join(folder, "QA")) if f.endswith(".jpg")]
        assert len(qa) == 1 and "합성" in qa[0]
        img = read_image(os.path.join(folder, "QA", qa[0]))
        # 사진(세로 1200 px) 아래에 '합성 장면입니다' 주의 줄이 들어가는 여백이 붙는다
        assert img.shape[1] == 1800 and img.shape[0] > 1200
        rows = _csv(os.path.join(folder, "개체별_결과.csv"))
        assert rows[0][-6:] == ["길이_SG_mm", "폭_SG_mm", "장폭비_SG", "면적_SG_mm2", "둘레_SG_mm", "원형도_SG"]
        assert len(rows) - 1 == len(res["rows"]) and all("합성" in r[0] for r in rows[1:])
        for r, sg in zip(rows[1:], res["sg_rows"]):
            assert float(r[-6]) == pytest.approx(sg["SG_L"], rel=1e-12)
            assert float(r[-5]) == pytest.approx(sg["SG_W"], rel=1e-12)
        with open(os.path.join(folder, "분석조건.json"), encoding="utf-8") as f:
            cond = json.load(f)
        assert cond["recipe"]["definition"] == "SG"
        text = json.dumps(cond, ensure_ascii=False)
        assert TOOL.SYNTHETIC_WARNING["code"] not in text


def test_합성_주의_줄은_분석_결과를_바꾸지_않는다(made):
    _out, got = made
    _export, res = got["base"]
    assert all(w.get("code") != TOOL.SYNTHETIC_WARNING["code"] for w in res.get("warnings") or [])
    again = analyze_image(read_image(got["source"]), auto=True, mm_per_px=got["mm_per_px"], recipe="종자")
    assert [r["SG_L"] for r in again["sg_rows"]] == [r["SG_L"] for r in res["sg_rows"]]
    assert np.array_equal(again["labels"], res["labels"])


def test_나_표는_세기와_요소_모양마다_한_행이고_분석과_맞다(made):
    out, got = made
    rows = _csv(os.path.join(out, "표_나_세기별_SG_L.csv"))
    assert rows[0] == TOOL.STRENGTH_HEADER and rows[0][0] == "자료"
    assert len(rows) == 1 + len(TOOL.STRENGTHS) * len(TOOL.KERNELS)
    assert all(r[0] == "합성" for r in rows[1:])
    table = got["strength"]
    assert [(r["세기"], r["요소 모양"]) for r in table] == [(n, k) for n in TOOL.STRENGTHS for k in TOOL.KERNELS]
    zero = [r for r in table if r["세기"] == 0]
    assert zero[0]["SG_L 평균_mm"] == zero[1]["SG_L 평균_mm"] and zero[0]["물체 수"] == zero[1]["물체 수"]
    assert zero[0]["지운 픽셀 수"] == 0 and zero[0]["사라지는 폭_px"] is None
    _export, base = got["base"]
    L = [r["SG_L"] for r in base["sg_rows"]]
    assert zero[0]["물체 수"] == len(base["rows"])
    assert zero[0]["SG_L 평균_mm"] == pytest.approx(float(np.mean(L)), rel=1e-12)
    assert zero[0]["SG_L 표준편차_mm"] == pytest.approx(float(np.std(L, ddof=1)), rel=1e-12)
    _export, thin = got["thin"]
    disk4 = [r for r in table if r["세기"] == 4 and r["요소 모양"] == "disk"][0]
    assert disk4["물체 수"] == len(thin["rows"])
    assert disk4["SG_L 평균_mm"] == pytest.approx(float(np.mean([r["SG_L"] for r in thin["sg_rows"]])), rel=1e-12)
    for r in table:
        if r["세기"] > 0:
            assert r["사라지는 폭_px"] == 2 * r["세기"] + 1
            assert r["지운 픽셀 수"] > 0


def test_다_표는_까락_낟알_13개의_회전별_범위(made):
    out, got = made
    rows = _csv(os.path.join(out, "표_다_회전별_SG_L_범위.csv"))
    assert rows[0] == TOOL.ROTATION_HEADER and len(rows) == 1 + 13
    assert all(r[0] == "합성" for r in rows[1:])
    grains = got["grains"]
    assert len(grains) == 13 and len({k for k, _a in grains}) == 13
    s = got["mm_per_px"]
    for r in got["rotation"]:
        for k in TOOL.KERNELS:
            values = r[k]
            assert len(values) == len(TOOL.ANGLES) and all(v > 0 for v in values)
            assert r["%s 범위_px" % k] == max(values) - min(values)
            assert r["%s 범위_mm" % k] == pytest.approx(r["%s 범위_px" % k] * s, rel=1e-12)


def test_모은_글에는_합성이라고_적고_경로는_상대_경로(made):
    out, got = made
    with open(os.path.join(out, "표_합성_확인.txt"), encoding="utf-8-sig", newline="") as f:
        text = f.read()
    assert "\r\n" in text and text.replace("\r\n", "\n") == got["text"]
    titles = [line for line in got["text"].split("\n") if line.startswith("[합성]")]
    assert len(titles) == 5
    assert "실제 사진이 아닙니다" in got["text"]
    assert out not in got["text"] and os.path.dirname(out) not in got["text"]
    assert "가로 1800 × 세로 1200 px" in got["text"]


def test_main_은_모은_글을_찍는다(monkeypatch, capsys, tmp_path):
    seen = {}

    def fake_run(out_dir):
        seen["out"] = out_dir
        return {"text": "[합성] 시험"}

    monkeypatch.setattr(TOOL, "run", fake_run)
    assert TOOL.main(["--out", str(tmp_path / "x")]) == 0
    assert seen["out"] == str(tmp_path / "x")
    assert "[합성] 시험" in capsys.readouterr().out
