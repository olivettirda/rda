"""화면 '자세히'의 물체 번호를 모두 적는지 봅니다(Phase 9b 마무리 독립 재확인 N-01).

엔진 message 는 번호를 다섯 개까지만 적고 나머지는 '외 n개'로 줄입니다(QA 그림·콘솔용, 그대로 둠).
화면 권고는 "'자세히'에 적힌 번호의 물체"를 보라고 하므로, 화면으로 보내는 message 사본에는 번호를 모두 적습니다.
"""
import pytest

from plantimg import pipeline
from plantimg.app import session


def _thin_fragments(n):
    labels = list(range(11, 11 + n))
    return {"code": "thin_fragments",
            "message": "까락·지경 제거로 물체 1개에서 잘려 나온 조각 %d개(번호 %s)가 따로 물체로 남았습니다. "
                       "이 세기는 폭이 9 px보다 좁은 부분을 지웁니다." % (n, pipeline._number_list(labels)),
            "details": {"labels": labels}}


@pytest.mark.parametrize("code,key", [("thin_fragments", "labels"), ("split_suspect", "labels"),
                                      ("large_object", "labels"),
                                      ("background_midtone_category", "evidence_labels")])
def test_여섯_개_이상이면_화면_message_에_번호를_모두_적는다(code, key):
    labels = [3, 7, 11, 12, 15, 20, 31]
    msg = "물체 %d개(번호 %s)가 있습니다." % (len(labels), pipeline._number_list(labels))
    assert "외 2개" in msg
    out = session.screen_message(code, msg, {key: labels})
    assert out == "물체 7개(번호 3, 7, 11, 12, 15, 20, 31)가 있습니다."


def test_다섯_개_이하면_그대로():
    w = _thin_fragments(5)
    assert session.screen_message(w["code"], w["message"], w["details"]) == w["message"]


def test_다른_code_나_글이_아닌_값은_그대로():
    w = _thin_fragments(8)
    assert session.screen_message("no_scale", w["message"], w["details"]) == w["message"]
    assert session.screen_message("thin_fragments", None, w["details"]) is None
    assert session.screen_message("thin_fragments", w["message"], None) == w["message"]


def test_엔진_message_는_그대로_두고_화면_사본만_바꾼다():
    w = _thin_fragments(8)
    before = w["message"]
    out = session.screen_message(w["code"], w["message"], w["details"])
    assert w["message"] == before and "외 3개" in before
    assert "번호 11, 12, 13, 14, 15, 16, 17, 18)" in out and "외" not in out


def test_화면_서버_결과의_message_에_번호를_모두_적고_보관본은_그대로다(tmp_path, monkeypatch):
    """화면 서버(GET result)가 screen_message 를 거쳐 보내는지 봅니다. 엔진 결과에 번호 여덟 개짜리 thin_fragments
    경고를 붙여(분석 함수를 감쌈) 화면 사본과 보관본(내보내기·QA 그림이 쓰는 엔진 결과)을 견줍니다."""
    import json
    import os
    import sys

    import numpy as np

    from plantimg.api import write_image
    from plantimg.app import engine as app_engine
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from p5_helpers import make_client  # noqa: E402

    fake = _thin_fragments(8)
    fake.update({"level": "warning", "advice": "QA 그림에서 그 번호의 물체를 확인해 주십시오.",
                 "banner": "까락·지경 제거로 잘린 조각 8개가 따로 남았습니다"})
    real = app_engine.analyze_image

    def wrapped(*a, **k):
        res = real(*a, **k)
        res["warnings"] = list(res.get("warnings") or []) + [dict(fake)]
        return res

    monkeypatch.setattr(app_engine, "analyze_image", wrapped)
    img = np.full((120, 160, 3), 255, np.uint8)
    img[40:80, 50:110] = 20
    folder = os.path.join(str(tmp_path), "사진 (합성)")
    os.makedirs(folder)
    path = os.path.join(folder, "합성.png")
    write_image(path, img)
    api = make_client(tmp_path)
    try:
        (pid,) = api.open(path)
        api.load(pid)
        api.analyze(pid)
        (w,) = [x for x in api.result(pid)["warnings"] if x["code"] == "thin_fragments"]
        assert "번호 11, 12, 13, 14, 15, 16, 17, 18)" in w["message"] and "외 3개" not in w["message"]
        arch = api.session.images[pid]
        (e,) = [x for x in arch.archives[arch.analysis]["result"]["warnings"] if x["code"] == "thin_fragments"]
        assert e["message"] == fake["message"] and "외 3개" in e["message"]
        assert w["details"] == e["details"] and w["banner"] == e["banner"]
    finally:
        api.session.close()
