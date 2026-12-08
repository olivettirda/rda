"""tools/phase3_qa.py: 근거가 0 인 흐린 테두리 경고는 화면에서만 '알림'입니다(사용자 결정 V-D1-01, 도구 쪽).

결정(docs/DECISIONS.md V-D1-01, 2026-12-08 '추천안대로'): 표본색 구성만으로 경고 조건이 맞아도 이 사진에 실제 근거가
0 이면 QA 그림의 경고 줄은 빼고, 화면에서만 '알림'으로 보입니다.

코어의 약속(plantimg/pipeline.py, V-D1-01 구현)
- 근거가 0 인 'edge_midtone_category' 는 level 'info', banner ''(빈 글)입니다.
- QA 그림에 주의 줄을 쓸지는 level 이 아니라 banner 가 빈 글인지로 정합니다(qa._check_banner·tool.banner_lines 가
  빈 글을 건너뜀).
- 화면의 '알림'은 (level == 'info' 이고 banner 가 빈 글)입니다. level 만으로 정하지 않습니다: 'no_scale'(축척 없음)도
  level 'info' 이지만 banner 가 있어 지금처럼 '주의'로 보입니다.

이 시험이 보는 도구의 약속
- 사진별 설명 줄: '알림'이면 '    알림 - <짧은 이름>: <message>', 아니면 예전 그대로 '    주의 - …'. 권고 줄은 같습니다.
- 화면 표의 '주의' 칸: '알림'이 아닌 경고의 이름만(축척 없음·분리 의심·근거가 있는 흐린 테두리). '알림'은 적지 않습니다.
- 범례: '알림'의 뜻을 한 문장으로 적습니다(DESIGN 7장 한 문장 한 뜻, cp949).
- QA 그림: '알림'은 여백에 주의 줄로 그리지 않습니다(빈 banner).
- CSV 는 예전 그대로입니다(열·순서 같음, 주의·알림을 쓰지 않음).
고치기 전 판(71f02ef + 코어 V-D1-01)에서는 '알림' 라벨·헬퍼·범례 줄이 없어 실패합니다.
"""

import csv
import importlib.util
import io
import os

import numpy as np
import pytest

from plantimg import pipeline
from plantimg.api import write_image
from plantimg.qa import NOTICE_LABEL

from tests.unit.test_pipeline_midtone_evidence import CHALKY, chalky_scene

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
S600 = 25.4 / 600


def load_tool():
    spec = importlib.util.spec_from_file_location("phase3_qa_tool_alert", os.path.join(ROOT, "tools", "phase3_qa.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


tool = load_tool()

# 코어 약속의 꼴을 따른 가짜 경고(글은 예입니다. pipeline 이 실제로 만드는 글은 아래 끝까지 돌리는 시험이 봅니다).
MIDTONE_ALERT = {
    "code": "edge_midtone_category", "level": "info",
    "message": ("배경과 '백색부' 사이의 중간색이 '투명부'로 분류됩니다. 테두리가 흐리면 '투명부' 면적이 실제보다 커질 수 "
                "있습니다. 이 사진에서는 배경과 '백색부' 사이의 테두리에 낀 '투명부' 픽셀이 없습니다."),
    "advice": "QA 그림에서 테두리에 잡힌 '투명부' 픽셀을 확인해 주십시오. 값은 보정하지 않았습니다.",
    "banner": "", "details": {"category": "투명부", "category_px_in_band_near_from": 0},
}
MIDTONE_WARNING = {
    "code": "edge_midtone_category", "level": "warning",
    "message": ("배경과 '배유' 사이의 중간색이 '배'로 분류됩니다. 테두리가 흐리면 '배' 면적이 실제보다 커질 수 "
                "있습니다. 이 사진에서는 물체 안 '배' 픽셀 413개 가운데 95개(23.0 %)가 배경에서 2 px 안의 "
                "테두리에 있습니다."),
    "advice": "배경을 '배'·'배유' 모두와 다른 색(예: 파랑)으로 바꿔 찍으면 줄어듭니다. 값은 보정하지 않았습니다.",
    "banner": "흐린 테두리가 '배' 범주로 잡힐 수 있습니다", "details": {"category": "배"},
}
SUSPECT = {
    "code": "split_suspect", "level": "warning",
    "message": "번호 옆 '?' 물체 1개(번호 2)는 둘레의 대부분이 분리선이나 다른 조각과 맞닿아 있습니다.",
    "advice": "QA 그림에서 확인해 주십시오. 값은 보정하지 않았습니다.",
    "banner": "분리 조각 1개는 낟알이 아닐 수 있습니다(번호 옆 ?)", "details": {"labels": [2]},
}
NO_SCALE = {
    "code": "no_scale", "level": "info",
    "message": "축척이 없어 길이·면적을 px 단위로 냈습니다.",
    "advice": "mm 단위로 내려면 사진의 dpi를 입력하거나 자로 축척을 정해 주십시오.",
    "banner": pipeline.NO_SCALE_BANNER, "details": {},
}


def fake_result(rgb, unit, warnings):
    h, w = rgb.shape[:2]
    labels = np.zeros((h, w), dtype=np.int32)
    labels[20:60, 20:60] = 1
    labels[20:60, 100:140] = 2
    objects = [{"label": 1, "area_px": 1600, "flags": []}, {"label": 2, "area_px": 1600, "flags": []}]
    return {"labels": labels, "rows": [], "unit": unit, "objects": objects, "excluded": [], "counts": {},
            "ratios": None, "colors": None, "category_labels": None, "category_names": None, "auto_info": None,
            "conditions": {}, "timings_s": {}, "warnings": list(warnings)}


def run_tool(tmp_path, monkeypatch, analyze, rgb=None, encoding=None):
    """analyze 를 analyze_image 대신 써서 사진 한 장으로 도구를 돌립니다. 돌려주는 값: (rows, 화면 글, 결과 폴더, banner 목록)."""
    seen = []
    real = tool.draw_qa

    def spy(*args, **kwargs):
        seen.append(kwargs.get("banner"))
        return real(*args, **kwargs)

    monkeypatch.setattr(tool, "draw_qa", spy)
    monkeypatch.setattr(tool, "analyze_image", analyze)
    src = tmp_path / "입력"
    src.mkdir()
    write_image(str(src / "사진 1.png"), rgb if rgb is not None else np.full((80, 160, 3), 10, dtype=np.uint8))
    out = tmp_path / "결과"
    if encoding:
        raw = io.BytesIO()
        stream = io.TextIOWrapper(raw, encoding=encoding, errors="strict", newline="\n")
    else:
        stream = io.StringIO()
    rows, failures = tool.run(str(src), str(out), recipe="종자", split=True, stream=stream)
    assert failures == []
    if encoding:
        stream.flush()
        text = raw.getvalue().decode(encoding)
    else:
        text = stream.getvalue()
    return rows, text, out, seen


# ---------------------------------------------------------------------------
# 판정 헬퍼
# ---------------------------------------------------------------------------

def test_알림_라벨과_판정은_level_info_와_빈_banner_둘_다():
    assert tool.ALERT_LABEL == "알림" and NOTICE_LABEL == "주의"
    assert tool.is_alert(MIDTONE_ALERT)
    assert tool.is_alert(dict(MIDTONE_ALERT, banner="   "))        # 빈칸만 있는 banner 도 주의 줄을 그리지 않음
    assert tool.is_alert(dict(MIDTONE_ALERT, banner=None))
    # level 만으로 정하지 않습니다: 축척 없음은 info 이지만 banner 가 있어 '주의'입니다.
    assert not tool.is_alert(NO_SCALE)
    # banner 가 비어도 level 이 'warning' 이면 '주의'입니다.
    assert not tool.is_alert(dict(MIDTONE_WARNING, banner=""))
    assert not tool.is_alert(MIDTONE_WARNING) and not tool.is_alert(SUSPECT)
    # level 이 없는 예전 결과는 예전처럼 '주의'입니다.
    old = dict(MIDTONE_WARNING)
    del old["level"]
    assert not tool.is_alert(old) and not tool.is_alert("문자열")
    assert tool.warning_label(MIDTONE_ALERT) == "알림" and tool.warning_label(NO_SCALE) == "주의"


def test_설명_줄은_알림이면_알림_라벨을_쓴다():
    lines = tool.warning_text_lines({"warnings": [NO_SCALE, MIDTONE_ALERT, SUSPECT]})
    assert lines == [
        "    주의 - 축척 없음: " + NO_SCALE["message"],
        "      권고: " + NO_SCALE["advice"],
        "      " + tool.NO_SCALE_TOOL_HINT,
        "    알림 - 흐린 테두리: " + MIDTONE_ALERT["message"],
        "      권고: " + MIDTONE_ALERT["advice"],
        "    주의 - 분리 의심: " + SUSPECT["message"],
        "      권고: " + SUSPECT["advice"],
    ]
    # 근거가 있는 흐린 테두리는 예전 그대로 '주의'입니다.
    assert tool.warning_text_lines({"warnings": [MIDTONE_WARNING]})[0] == ("    주의 - 흐린 테두리: "
                                                                          + MIDTONE_WARNING["message"])


def test_주의_칸_이름은_알림을_빼고_알림_이름은_따로():
    res = {"warnings": [NO_SCALE, MIDTONE_ALERT, SUSPECT]}
    assert tool.notice_names(res) == ["축척 없음", "분리 의심"]
    assert tool.alert_names(res) == ["흐린 테두리"]
    # 예전 헬퍼 warning_names 는 예전처럼 모든 경고의 이름입니다(지우지 않음).
    assert tool.warning_names(res) == ["축척 없음", "흐린 테두리", "분리 의심"]
    # 같은 이름이 '주의'와 '알림' 둘 다 있으면(범주가 둘: 하나는 근거 있음) '주의' 칸에 적습니다.
    both = {"warnings": [MIDTONE_ALERT, dict(MIDTONE_WARNING, details={"category": "배"})]}
    assert tool.notice_names(both) == ["흐린 테두리"] and tool.alert_names(both) == ["흐린 테두리"]
    assert tool.notice_names({"warnings": []}) == [] and tool.notice_names({}) == []


# ---------------------------------------------------------------------------
# 도구를 끝까지(가짜 경고)
# ---------------------------------------------------------------------------

def test_도구_화면_알림_줄_주의_칸_범례_QA그림_CSV(tmp_path, monkeypatch):
    rows, text, out, seen = run_tool(tmp_path, monkeypatch,
                                     lambda rgb, **kw: fake_result(rgb, "px", [NO_SCALE, MIDTONE_ALERT, SUSPECT]),
                                     encoding="cp949")
    # QA 그림: 알림은 주의 줄로 그리지 않습니다(빈 banner 는 넘기지 않음).
    assert seen == [[NO_SCALE["banner"], SUSPECT["banner"]]]
    # 화면 설명 줄
    assert ("    주의 - 축척 없음: " + NO_SCALE["message"] + "\n") in text
    assert ("    알림 - 흐린 테두리: " + MIDTONE_ALERT["message"] + "\n"
            "      권고: " + MIDTONE_ALERT["advice"] + "\n") in text
    assert "주의 - 흐린 테두리" not in text
    # 화면 표의 '주의' 칸: 알림은 빼고 적습니다.
    assert rows[0]["주의"] == "축척 없음, 분리 의심"
    assert "| 축척 없음, 분리 의심 |" in text
    # 범례에 '알림'의 뜻 한 줄
    assert tool.ALERT_LEGEND in tool.legend_lines(alerts=True) and tool.ALERT_LEGEND in text
    # CSV: 열과 순서는 예전 그대로이고 주의·알림 글을 쓰지 않습니다.
    raw = (out / tool.SUMMARY_FILE).read_bytes().decode("utf-8-sig")
    with open(out / tool.SUMMARY_FILE, encoding="utf-8-sig", newline="") as f:
        table = list(csv.DictReader(f))
    assert list(table[0].keys()) == tool.COLUMNS
    for part in ("알림", "흐린 테두리", "축척 없음", MIDTONE_ALERT["message"]):
        assert part not in raw


def test_알림만_있으면_QA그림에_여백이_없고_주의_칸은_빈다(tmp_path, monkeypatch):
    rows, text, out, seen = run_tool(tmp_path, monkeypatch,
                                     lambda rgb, **kw: fake_result(rgb, "mm", [MIDTONE_ALERT]))
    assert seen == [None]
    assert rows[0]["주의"] == ""
    assert "    알림 - 흐린 테두리: " in text and "주의 - " not in text


def test_알림_범례는_한_문장에_한_뜻이고_cp949():
    line = tool.ALERT_LEGEND
    line.encode("cp949")
    assert "'알림'" in line and "근거" in line
    assert "!" not in line and "번호 알약" not in line
    # 문장마다 끝에 '다.'(한 문장에 한 뜻: 두 뜻은 두 문장)
    body = line.split(":", 1)[1].strip()
    parts = [p for p in body.split(". ") if p]
    assert len(parts) <= 2 and all(p.rstrip(".").endswith("다") for p in parts)
    assert "QA 그림" in line and "'주의' 칸" in line


# ---------------------------------------------------------------------------
# 실제 pipeline(심복백 장면, 근거 0)으로 끝까지
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("mm_per_px", [S600, None])
def test_심복백_근거0_장면은_QA그림에_흐린_테두리_줄이_없고_화면에만_알림(tmp_path, monkeypatch, mm_per_px):
    rgb = chalky_scene(600)
    got = []

    def analyze(img, **kw):
        res = pipeline.analyze_image(img, CHALKY, mm_per_px=mm_per_px)
        got.append(res)
        return res

    rows, text, out, seen = run_tool(tmp_path, monkeypatch, analyze, rgb=rgb, encoding="cp949")
    (res,) = got
    mid = [w for w in res["warnings"] if w["code"] == "edge_midtone_category"]
    assert len(mid) == 1 and mid[0]["level"] == "info" and mid[0]["banner"] == ""
    assert mid[0]["details"][pipeline.EDGE_EVIDENCE_KEY] == 0
    assert ("    알림 - 흐린 테두리: " + mid[0]["message"] + "\n") in text
    assert "주의 - 흐린 테두리" not in text
    if mm_per_px is None:
        assert seen == [[pipeline.NO_SCALE_BANNER]]
        assert rows[0]["주의"] == "축척 없음"
    else:
        assert seen == [None]
        assert rows[0]["주의"] == ""
    # QA 그림 파일(사진 아래 여백)에 흐린 테두리 줄이 없습니다: 축척이 있으면 여백이 없고 사진과 같은 크기입니다.
    from plantimg.api import read_image
    qa_img = read_image(str(out / "사진 1_QA.jpg"))
    if mm_per_px is None:
        assert qa_img.shape[0] > rgb.shape[0]
    else:
        assert qa_img.shape == rgb.shape
