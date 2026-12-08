"""tools/phase3_qa.py: 범례의 '알림' 줄(ALERT_LEGEND)은 이번 실행에 '알림'이 하나라도 있을 때만 적습니다(검증 VI-05).

VI-05: '알림'(사용자 결정 V-D1-01, 근거가 0 인 경고)이 하나도 없는 실행(시범 세 장 등)에서도 범례 끝에 '알림'의 뜻
줄이 늘 나와, 화면에 없는 라벨을 설명했습니다.

약속(tools/phase3_qa.py, 고친 뒤)
- legend_lines(alerts=False)(기본)는 ALERT_LEGEND 를 넣지 않고, legend_lines(alerts=True)는 넣습니다. 다른 줄과 순서는
  같습니다(ALERT_LEGEND 는 '외 N건' 줄 다음, 마지막 '값은 … 잰 그대로' 줄 앞).
- run 은 사진별 설명 줄에 '알림'(is_alert)이 하나라도 있었을 때만 ALERT_LEGEND 를 화면에 씁니다.
고치기 전 판(a3d1889)에서는 legend_lines 가 인자를 받지 않고 늘 ALERT_LEGEND 를 넣어 실패합니다.
"""

import importlib.util
import io
import os

import numpy as np

from plantimg.api import write_image

from tests.unit.test_qa_tool_alert import MIDTONE_ALERT, NO_SCALE, SUSPECT, fake_result

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def load_tool():
    spec = importlib.util.spec_from_file_location("phase3_qa_alert_legend", os.path.join(ROOT, "tools", "phase3_qa.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


tool = load_tool()


def run_pictures(tmp_path, monkeypatch, warnings_by_name):
    """사진 여러 장으로 도구를 돌립니다. warnings_by_name: {사진 이름: 그 사진의 경고 목록}. 돌려주는 값: 화면 글."""
    src = tmp_path / "입력"
    src.mkdir()
    order = []
    for name in warnings_by_name:
        write_image(str(src / name), np.full((80, 160, 3), 10, dtype=np.uint8))
        order.append(name)
    calls = []

    def analyze(rgb, **kw):
        calls.append(1)
        name = sorted(order)[len(calls) - 1]          # list_images 는 이름 순서입니다
        return fake_result(rgb, "mm", warnings_by_name[name])

    monkeypatch.setattr(tool, "analyze_image", analyze)
    stream = io.StringIO()
    rows, failures = tool.run(str(src), str(tmp_path / "결과"), recipe="종자", split=True, stream=stream)
    assert failures == [] and len(rows) == len(order)
    return stream.getvalue()


def test_legend_lines_는_알림이_있을_때만_알림_줄을_넣는다():
    plain = tool.legend_lines()
    with_alert = tool.legend_lines(alerts=True)
    assert tool.ALERT_LEGEND not in plain
    assert tool.legend_lines(alerts=False) == plain
    assert with_alert.count(tool.ALERT_LEGEND) == 1
    # 다른 줄과 순서는 같고, 알림 줄은 마지막 줄('값은 … 잰 그대로') 바로 앞입니다.
    assert [x for x in with_alert if x != tool.ALERT_LEGEND] == plain
    assert with_alert[-2] == tool.ALERT_LEGEND and "잰 그대로" in with_alert[-1]


def test_알림이_없는_실행의_화면에는_알림_범례가_없다(tmp_path, monkeypatch):
    text = run_pictures(tmp_path, monkeypatch, {"사진 1.png": [NO_SCALE, SUSPECT], "사진 2.png": []})
    assert tool.ALERT_LEGEND not in text
    assert "'%s'" % tool.ALERT_LABEL not in text and "    %s - " % tool.ALERT_LABEL not in text   # 경로에는 시험 이름이 있음
    for line in tool.legend_lines():
        assert line in text


def test_알림이_한_장에라도_있으면_화면에_알림_범례가_한_번_있다(tmp_path, monkeypatch):
    text = run_pictures(tmp_path, monkeypatch, {"사진 1.png": [NO_SCALE], "사진 2.png": [MIDTONE_ALERT]})
    assert text.count(tool.ALERT_LEGEND) == 1
    assert "    알림 - 흐린 테두리: " in text
    for line in tool.legend_lines(alerts=True):
        assert line in text


def test_시범_세_장에는_알림이_없고_알림_범례도_없다(tmp_path):
    src = tool.make_demo_inputs(str(tmp_path / "시범"))
    stream = io.StringIO()
    rows, failures = tool.run(src, str(tmp_path / "결과"), stream=stream)
    text = stream.getvalue()
    assert failures == [] and len(rows) == 3
    assert "    알림 - " not in text
    assert tool.ALERT_LEGEND not in text
    for line in tool.legend_lines():
        assert line in text
