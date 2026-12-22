"""Phase 10(2026-12-22) 뺄 물체 후보 표시: 화면 서버(plantimg.app.session)의 rows[].mark 와 알림, 내보내기.

계획 P10-2·P10-3:
- rows[].mark 는 물체마다 한 글자이고 우선순위 '?' > '△' > '싸' > '!' 입니다(QA 그림과 같은 qa.mark_for_flags).
  rows[].flags 에는 엔진 표시 이름('odd_shape'·'short_piece')이 그대로 있습니다(화면의 '주의' 칸이 글로 적음).
- 알림 'odd_shape_objects'·'short_pieces' 는 /result 의 warnings 에 있고, 화면 권고에는 'QA 그림'이 없습니다
  (session.screen_advice, MC-6 규칙). 번호가 여섯 개 이상이면 화면 message 는 번호를 모두 적습니다(N-01 규칙).
- 화면에서 내보낸 결과표(CSV)에는 표시·알림 글이 없고, 분석조건.json 에는 알림 code 가 남습니다.
화면 서버는 Flask 시험 손님(tests/unit/test_app_api.Api)으로 부릅니다. 장면은 tests/unit/object_mark_scenes.py 의 합성
장면(PNG 에 600 dpi)입니다. 기대값은 같은 사진·축척·설정으로 엔진(analyze_image)을 바로 부른 결과의 flags 입니다.
고치기 전 판(5fafaa3)에서는 표시·알림이 없어 이 파일의 시험이 실패합니다.
"""

import json
import os

import pytest

from plantimg import qa
from plantimg.api import write_image
from plantimg.app import session as SS

from . import object_mark_scenes as S
from .test_app_sg_api import analyzed, direct, make_client
from .test_app_api import load_tool

CODES = ("odd_shape_objects", "short_pieces")


@pytest.fixture(scope="module")
def scene_path(tmp_path_factory):
    tool = load_tool()
    src = tmp_path_factory.mktemp("뺄 물체 후보 (합성)")
    out = {}
    for name, kinds in (("main", S.MAIN_KINDS), ("many", ["grain"] * 10 + ["L"] * 7 + ["short"] * 2)):
        path = str(src / ("%s 장면.png" % name))
        write_image(path, S.scene(kinds))
        tool._add_png_dpi(path, 600)
        out[name] = (path, kinds)
    return out


def _engine(path, res):
    from plantimg.api import read_image
    return direct(read_image(path), res, settings=res["settings"]["given"])


def test_rows_의_mark_와_flags_는_엔진_표시를_따른다(tmp_path, scene_path):
    path, kinds = scene_path["main"]
    c = make_client(tmp_path)
    try:
        _, res = analyzed(c, path)
        eng = _engine(path, res)
        want = {int(o["label"]): list(o["flags"]) for o in eng["objects"]}
        assert any("odd_shape" in f for f in want.values()) and any("short_piece" in f for f in want.values())
        by_kind = S.kinds_by_label(eng, kinds)
        assert len(res["rows"]) == len(want)
        for row in res["rows"]:
            k = row["label"]
            assert row["flags"] == want[k]
            assert row["mark"] == qa.mark_for_flags(want[k])
            assert row["mark"] == {"grain": "", "L": "△", "big": "△", "short": "싸", "dust": ""}[by_kind[k]]
    finally:
        c.session.close()


def test_알림_둘은_화면_권고에_QA_그림이_없고_번호를_모두_적는다(tmp_path, scene_path):
    path, kinds = scene_path["many"]
    c = make_client(tmp_path)
    try:
        _, res = analyzed(c, path)
        by = {w["code"]: w for w in res["warnings"]}
        for code in CODES:
            w = by[code]
            assert w["level"] == "info" and w["kind"] == SS.notice_kind(w) == "주의"     # banner 가 있어 '주의'
            assert "QA 그림" not in w["advice"] and w["advice"] == SS.SCREEN_ADVICE[code]
            labels = w["details"]["labels"]
            assert "번호 %s)" % ", ".join(map(str, labels)) in w["message"]          # 줄이지 않은 번호 전체
        assert len(by["odd_shape_objects"]["details"]["labels"]) == 7
        # 재수정(2026-12-22, 독립 검증 V2-V2-04·V2-V2-02): 화면 권고는 '번호 옆 △ 물체를 확인'이 아니라 표시가 붙은 물체를
        # 모두 고르는 개체 표 위 단추를 가리킵니다(맞춤 배율에서 숨는 번호 알약, 글자가 다른 물체도 고름). 예전 기대값은
        # '"번호 옆 △" in 권고, "번호 옆 싸" in 권고'였습니다(docs/DECISIONS.md 2026-12-22 Phase 10 재수정 F-4).
        assert by["odd_shape_objects"]["advice"].startswith("개체 표 위 [△] 단추를 누르면 ")
        assert by["short_pieces"]["advice"].startswith("개체 표 위 [싸] 단추를 누르면 ")
    finally:
        c.session.close()


def test_화면_우선순위는_QA_그림과_같은_함수다():
    assert SS.mark_for_flags is qa.mark_for_flags


def test_화면에서_내보낸_결과표에는_표시가_없고_분석조건_json_에는_알림이_남는다(tmp_path, scene_path):
    path, kinds = scene_path["main"]
    c = make_client(tmp_path)
    try:
        analyzed(c, path)
        out = c.done(c.post("/api/export", {}))
        folder = out["folder"]
        names = os.listdir(folder)
        csvs = [n for n in names if n.endswith(".csv")]
        assert csvs
        for n in csvs:
            raw = open(os.path.join(folder, n), "rb").read().decode("utf-8-sig")
            for word in ("odd_shape", "short_piece", "△", "싸라기", "모양이 다른", "번호 옆"):
                assert word not in raw, (n, word)
        with open(os.path.join(folder, "분석조건.json"), encoding="utf-8") as f:
            blob = json.dumps(json.load(f), ensure_ascii=False)
        for code in CODES:
            assert code in blob
    finally:
        c.session.close()
