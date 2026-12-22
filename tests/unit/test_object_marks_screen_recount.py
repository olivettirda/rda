"""Phase 10 재수정 2차(2026-12-22, 독립 재확인 R 의 지적 R-01): 화면 '주의·알림' 칸의 뺄 물체 후보 알림 둘
('odd_shape_objects'·'short_pieces')은 사용자가 뺀 물체를 빼고 다시 셉니다.

지적: 재수정(F)으로 화면 권고가 '개체 표 위 [△] 단추를 누르면 …'이 되었는데, 표시가 붙은 물체를 모두 빼면 그 단추는 0 으로
꺼집니다. 그런데 화면 알림은 분석 때 글 그대로 남아, 누를 수 없는 단추를 누르라고 했습니다.
고친 규칙(docs/DECISIONS.md 2026-12-22 Phase 10 재수정 2차 표, docs/SPEC.md 5.6)
  - 세는 곳은 화면 서버입니다(plantimg.app.session.screen_mark_warning). 내보낸 QA 그림 주의 줄(plantimg.export._result_for_qa)과
    같은 엔진 함수(plantimg.pipeline.object_mark_banner·object_mark_message)로 셉니다. /result 의 warnings 와, 뺀 물체가
    바뀌는 요청(빼기·되살리기·되돌리기·다시 하기)의 답 'mark_warnings' 가 같은 글을 보냅니다.
  - 표시가 붙은 물체 가운데 뺀 것이 없으면 분석 때 글 그대로입니다.
  - 일부를 뺐으면 남은 물체로 banner·message·details 를 다시 씁니다(권고는 그대로: 단추가 남은 수로 켜져 있음).
  - 모두 뺐으면 '모양이 다른 물체 n개(번호 …)를 모두 뺐습니다.' 꼴의 알림(banner 없음, '알림')으로 바꾸고, 권고는 단추가
    아니라 [되살리기]를 가리킵니다.
  - 엔진 결과(분석 기록)와 분석조건.json 의 알림은 바꾸지 않습니다(SPEC 5.6).
재수정 3차(2026-12-22, 독립 재확인 R2 의 새 지적 R2-01): 모두 뺐을 때의 화면 알림도 번호를 모두 적습니다(예전에는
'번호 1, 2, 3, 4, 5 외 n개'로 줄여, 권고가 고르라는 물체의 번호 일부를 화면 어디에서도 알 수 없었습니다. DECISIONS MC-9·N-01
의 '화면 사본은 번호를 모두 적음'과 어긋남). 일부를 뺐을 때와 같은 규칙입니다. 엔진 글(분석조건.json)은 그대로 줄여 적습니다.
화면 서버는 Flask 시험 손님으로 부릅니다. 장면은 tests/unit/object_mark_scenes.py 의 합성 장면(PNG 에 600 dpi)입니다.
고치기 전 판(8dbfd7f)에서는 /result 의 알림이 분석 때 글 그대로이고 답에 'mark_warnings' 가 없어 이 파일의 시험이 실패합니다.
"""

import json
import os

import pytest

from plantimg import pipeline
from plantimg.api import write_image
from plantimg.app import session as SS

from . import object_mark_scenes as S
from .test_app_api import load_tool
from .test_app_sg_api import analyzed, make_client

CODES = {"odd_shape_objects": "odd_shape", "short_pieces": "short_piece"}
ALL_GONE = {"odd_shape_objects": "모양이 다른 물체 %d개(번호 %s)를 모두 뺐습니다.",
            "short_pieces": "짧은 물체 %d개(번호 %s)를 모두 뺐습니다."}
ALL_GONE_ADVICE = "되살리려면 개체 표에서 그 물체를 골라 [되살리기]를 누르십시오."


@pytest.fixture(scope="module")
def scenes(tmp_path_factory):
    tool = load_tool()
    src = tmp_path_factory.mktemp("알림 다시 세기 (합성)")
    out = {}
    for name, rgb in (("main", S.scene(S.MAIN_KINDS)), ("both", S.both_scene()), ("seven", S.scene(S.SEVEN_KINDS))):
        path = str(src / ("%s 장면.png" % name))
        write_image(path, rgb)
        tool._add_png_dpi(path, 600)
        out[name] = path
    return out


@pytest.fixture
def client(tmp_path):
    c = make_client(tmp_path)
    yield c
    c.session.close()


def marks_of(warnings):
    return {w["code"]: w for w in warnings if w["code"] in CODES}


def flagged(res, flag):
    return [r["label"] for r in res["rows"] if flag in r["flags"]]


def engine_objects(client, pid):
    """화면 서버가 가진 엔진 결과의 물체(번호·표시). 기대값을 같은 엔진 함수로 셈하는 데 씁니다."""
    session = client.session
    img = session._img(pid)
    return [{"label": int(o["label"]), "flags": list(o.get("flags") or [])}
            for o in img.archives[img.analysis]["result"]["objects"]]


def post(client, pid, path, body=None):
    r = client.post("/api/images/%s/%s" % (pid, path),
                    dict({"base_version": client.info(pid)["version"]}, **(body or {})))
    assert r.status_code == 200, r.get_json()
    return r.get_json()


def check_all_gone(item, code, labels):
    assert item["banner"] == "" and item["kind"] == "알림" == SS.notice_kind(item) and item["level"] == "info"
    # 번호는 모두 적습니다(재수정 3차 R2-01. 예전에는 pipeline._number_list 로 다섯 개까지만)
    assert item["message"] == ALL_GONE[code] % (len(labels), ", ".join(str(k) for k in labels))
    assert " 외 " not in item["message"]
    assert item["advice"] == ALL_GONE_ADVICE
    text = item["message"] + item["advice"]
    assert "[△]" not in text and "[싸]" not in text and "단추를 누르면" not in text, "누를 수 없는 단추를 가리키지 않습니다"
    assert "!" not in text and "QA" not in text
    text.encode("cp949")
    assert item["details"]["excluded_labels"] == labels and item["details"]["labels"] == []


def test_표시가_붙은_물체를_모두_빼면_알림이_모두_뺐음으로_바뀌고_되돌리면_돌아온다(client, scenes):
    pid, res = analyzed(client, scenes["main"])
    before = marks_of(res["warnings"])
    assert set(before) == set(CODES)
    odd = flagged(res, "odd_shape")
    assert len(odd) == 2
    # [△]로 고른 둘을 뺍니다: 모양 다름 알림만 바뀌고 짧은 물체 알림은 그대로
    answer = post(client, pid, "edit", {"action": "exclude", "labels": odd})
    got = marks_of(answer["mark_warnings"])
    check_all_gone(got["odd_shape_objects"], "odd_shape_objects", odd)
    assert got["short_pieces"] == before["short_pieces"]
    assert marks_of(client.result(pid)["warnings"]) == got, "/result 와 답이 같은 글입니다"
    # 되돌리기: 분석 때 글로 돌아옵니다
    undone = post(client, pid, "undo")
    assert marks_of(undone["mark_warnings"]) == before
    assert marks_of(client.result(pid)["warnings"]) == before
    # 다시 하기: 다시 '모두 뺐음'
    redone = post(client, pid, "redo")
    assert marks_of(redone["mark_warnings"]) == got
    assert marks_of(client.result(pid)["warnings"]) == got
    # 되살리기: 분석 때 글
    back = post(client, pid, "edit", {"action": "include", "labels": odd})
    assert marks_of(back["mark_warnings"]) == before
    assert marks_of(client.result(pid)["warnings"]) == before
    # 알림의 순서(WARNING_ORDER 끝)는 그대로입니다
    assert [w["code"] for w in client.result(pid)["warnings"]] == [w["code"] for w in res["warnings"]]


def test_일부만_빼면_남은_물체로_엔진과_같은_규칙으로_다시_센다(client, scenes):
    pid, res = analyzed(client, scenes["main"])
    before = marks_of(res["warnings"])
    odd = flagged(res, "odd_shape")
    gone, keep = odd[0], odd[1]
    answer = post(client, pid, "edit", {"action": "exclude", "labels": [gone]})
    item = marks_of(answer["mark_warnings"])["odd_shape_objects"]
    remaining = [o for o in engine_objects(client, pid) if o["label"] != gone]
    assert item["banner"] == pipeline.object_mark_banner("odd_shape_objects", remaining)
    assert item["banner"] == "모양이 다른 물체 1개는 낟알이 아닐 수 있습니다(번호 옆 △)"
    assert item["message"] == pipeline.object_mark_message("odd_shape_objects", remaining)
    assert item["message"].startswith("번호 옆 '△' 물체 1개(번호 %d)는 " % keep)
    assert item["advice"] == before["odd_shape_objects"]["advice"] == SS.SCREEN_ADVICE["odd_shape_objects"]
    assert item["kind"] == "주의" and item["level"] == "info"
    d = item["details"]
    assert d["labels"] == [keep] and d["marks"] == [{"mark": "△", "labels": [keep]}] and d["excluded_labels"] == [gone]
    # 물체마다의 값(충실도·넓이 비)은 남은 번호와 같은 차례로 줄입니다
    old = before["odd_shape_objects"]["details"]
    i = old["labels"].index(keep)
    assert d["solidity"] == [old["solidity"][i]] and d["area_to_median"] == [old["area_to_median"][i]]
    assert marks_of(client.result(pid)["warnings"])["odd_shape_objects"] == item


def test_표시가_없는_물체만_빼면_알림은_분석_때_그대로다(client, scenes):
    pid, res = analyzed(client, scenes["main"])
    before = marks_of(res["warnings"])
    plain = [r["label"] for r in res["rows"] if not r["flags"]][:3]
    answer = post(client, pid, "edit", {"action": "exclude", "labels": plain})
    assert marks_of(answer["mark_warnings"]) == before
    assert marks_of(client.result(pid)["warnings"]) == before


def test_두_표시가_다_붙은_물체를_빼면_두_알림을_함께_다시_센다(client, scenes):
    """두 표시 장면: 작은 'ㄴ' 자(모양 다름 + 싸라기 의심, 번호 옆 '△')와 짧은 조각(싸라기 의심, '싸'). 'ㄴ' 자를 빼면
    모양 다름 알림은 '모두 뺐음'이 되고, 짧은 물체 알림은 남은 하나로 '(번호 옆 싸)'가 됩니다(QA 그림 줄과 같은 규칙)."""
    pid, res = analyzed(client, scenes["both"])
    both = [r["label"] for r in res["rows"] if {"odd_shape", "short_piece"} <= set(r["flags"])]
    only = [r["label"] for r in res["rows"] if r["flags"] == ["short_piece"]]
    assert len(both) == 1 and len(only) == 1
    assert marks_of(res["warnings"])["short_pieces"]["banner"] == "짧은 물체 2개는 싸라기일 수 있습니다(번호 옆 싸·△)"
    answer = post(client, pid, "edit", {"action": "exclude", "labels": both})
    got = marks_of(answer["mark_warnings"])
    check_all_gone(got["odd_shape_objects"], "odd_shape_objects", both)
    assert got["short_pieces"]["banner"] == "짧은 물체 1개는 싸라기일 수 있습니다(번호 옆 싸)"
    assert got["short_pieces"]["message"].startswith("번호 옆 '싸' 물체 1개(번호 %d)는 " % only[0])
    # 나머지 하나도 빼면 짧은 물체 알림도 '모두 뺐음'(수는 표시 수 둘, 번호는 둘 다)
    answer = post(client, pid, "edit", {"action": "exclude", "labels": only})
    check_all_gone(marks_of(answer["mark_warnings"])["short_pieces"], "short_pieces", sorted(both + only))


def test_표시_물체가_여섯_개_넘어도_모두_빼면_화면_알림은_번호를_모두_적는다(client, scenes):
    """재수정 3차 R2-01: 모양 다름 7개·짧은 물체 7개 장면(합성). 모두 빼면 화면 알림('…를 모두 뺐습니다.')은 일곱 번호를 모두
    적습니다(일부를 뺐을 때처럼. 화면 사본 규칙 MC-9·N-01). 권고는 '그 물체를 골라 [되살리기]'이므로 번호가 다 있어야 합니다.
    엔진 글(분석 기록, 분석조건.json)은 예전처럼 다섯 개까지 적고 '외 2개'로 줄입니다(QA 그림 줄·콘솔용 글 그대로)."""
    pid, res = analyzed(client, scenes["seven"])
    odd, short = flagged(res, "odd_shape"), flagged(res, "short_piece")
    assert len(res["rows"]) == len(S.SEVEN_KINDS) == 28
    assert len(odd) == 7 and len(short) == 7 and not set(odd) & set(short), (odd, short)
    before = marks_of(res["warnings"])
    img = client.session._img(pid)
    engine = {w["code"]: w for w in img.archives[img.analysis]["result"]["warnings"] if w["code"] in CODES}
    assert " 외 2개)" in engine["odd_shape_objects"]["message"], "엔진 글은 줄여 적습니다(그대로)"
    assert " 외 " not in before["odd_shape_objects"]["message"], "분석 때 화면 글은 이미 번호를 모두 적습니다(N-01)"
    # 모양 다름 일곱을 모두 뺌
    answer = post(client, pid, "edit", {"action": "exclude", "labels": odd})
    got = marks_of(answer["mark_warnings"])
    check_all_gone(got["odd_shape_objects"], "odd_shape_objects", odd)
    assert got["odd_shape_objects"]["message"] == "모양이 다른 물체 7개(번호 %s)를 모두 뺐습니다." % ", ".join(map(str, odd))
    assert got["short_pieces"] == before["short_pieces"]
    assert marks_of(client.result(pid)["warnings"]) == got, "/result 와 답이 같은 글입니다"
    # 짧은 물체는 하나만 빼면 남은 여섯을 모두 적고(일부를 뺀 경우, 예전 규칙), 나머지도 빼면 일곱을 모두 적습니다
    answer = post(client, pid, "edit", {"action": "exclude", "labels": short[:1]})
    part = marks_of(answer["mark_warnings"])["short_pieces"]
    assert part["kind"] == "주의" and part["details"]["labels"] == short[1:]
    assert "(번호 %s)" % ", ".join(map(str, short[1:])) in part["message"] and " 외 " not in part["message"]
    answer = post(client, pid, "edit", {"action": "exclude", "labels": short[1:]})
    gone = marks_of(answer["mark_warnings"])["short_pieces"]
    check_all_gone(gone, "short_pieces", short)
    assert gone["message"] == "짧은 물체 7개(번호 %s)를 모두 뺐습니다." % ", ".join(map(str, short))
    # 되돌리기 두 번: 일부 → 분석 때 글
    assert marks_of(post(client, pid, "undo")["mark_warnings"])["short_pieces"] == part
    assert marks_of(post(client, pid, "undo")["mark_warnings"])["short_pieces"] == before["short_pieces"]
    # 엔진 결과·분석조건.json 의 글은 그대로(줄여 적은 엔진 글)
    post(client, pid, "redo")
    post(client, pid, "redo")
    after = {w["code"]: w for w in img.archives[img.analysis]["result"]["warnings"] if w["code"] in CODES}
    assert after == engine
    out = client.done(client.post("/api/export", {}))
    with open(os.path.join(out["folder"], "분석조건.json"), encoding="utf-8") as f:
        blob = json.dumps(json.load(f), ensure_ascii=False)
    assert engine["odd_shape_objects"]["message"] in blob and engine["short_pieces"]["message"] in blob
    assert "모두 뺐습니다" not in blob


def test_엔진_결과와_분석조건_json_의_알림은_뺀_뒤에도_분석_때_그대로다(client, scenes):
    pid, res = analyzed(client, scenes["main"])
    img = client.session._img(pid)
    engine_before = json.dumps(img.archives[img.analysis]["result"]["warnings"], ensure_ascii=False, sort_keys=True)
    marked = flagged(res, "odd_shape") + flagged(res, "short_piece")
    post(client, pid, "edit", {"action": "exclude", "labels": marked})
    assert all(w["banner"] == "" for w in marks_of(client.result(pid)["warnings"]).values())
    assert json.dumps(img.archives[img.analysis]["result"]["warnings"], ensure_ascii=False,
                      sort_keys=True) == engine_before
    out = client.done(client.post("/api/export", {}))
    with open(os.path.join(out["folder"], "분석조건.json"), encoding="utf-8") as f:
        blob = json.dumps(json.load(f), ensure_ascii=False)
    for w in json.loads(engine_before):
        if w["code"] in CODES:
            assert w["code"] in blob and w["message"] in blob, w["code"]       # 분석 조건의 경고는 code·message
    assert "모두 뺐습니다" not in blob


def test_바뀐_것이_없는_빼기의_답에도_지금_알림이_붙는다(client, scenes):
    """분석한 사진의 빼기·되살리기·되돌리기·다시 하기 답에는 늘 지금 상태로 센 두 알림이 붙습니다(화면은 받은 code 의
    알림만 바꿈). 이미 뺀 번호를 또 빼면(바뀐 것 없음) 같은 글입니다."""
    pid, res = analyzed(client, scenes["main"])
    odd = flagged(res, "odd_shape")
    answer = post(client, pid, "edit", {"action": "exclude", "labels": odd})
    assert isinstance(answer["mark_warnings"], list) and len(answer["mark_warnings"]) == 2
    same = post(client, pid, "edit", {"action": "exclude", "labels": odd})      # 바뀐 것 없음
    assert same["changed"] == [] and marks_of(same["mark_warnings"]) == marks_of(answer["mark_warnings"])


def test_그_알림이_없는_사진의_답은_예전과_같은_키다(client, tmp_path):
    """물체 9개(표시를 세지 않음) 사진: 다시 셀 알림이 없으므로 답에 'mark_warnings' 가 없습니다(예전 응답 키 그대로)."""
    from .test_app_sg_api import BASE_EDIT_KEYS
    tool = load_tool()
    os.makedirs(str(tmp_path / "사진"))
    path = str(tmp_path / "사진" / "물체 아홉.png")
    write_image(path, S.scene(S.NINE_KINDS))
    tool._add_png_dpi(path, 600)
    pid, res = analyzed(client, path)
    assert not marks_of(res["warnings"])
    answer = post(client, pid, "edit", {"action": "exclude", "labels": [res["rows"][0]["label"]]})
    assert set(answer) == BASE_EDIT_KEYS


def read_doc(*parts):
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    with open(os.path.join(root, *parts), encoding="utf-8") as f:
        return f.read()


def test_문서는_재수정_2차의_규칙을_적는다():
    """사용법 5.1·9.4, SPEC 5.6, DESIGN 2.4, DECISIONS 재수정 2차 표가 코드의 규칙(화면 다시 세기, 표 도구 줄 맞추기)을 적습니다."""
    guide = read_doc("docs", "사용법.md")
    assert "빼면 '주의·알림' 칸의 그 글도 남은 물체로 다시 셉니다" in guide                       # 5.1
    assert "이때 권고는 단추 대신 [되살리기]를 가리킵니다." in guide
    assert "단추가 보여도 표 도구 줄은 단추가 없을 때보다 늘지 않습니다" in guide
    assert "화면 '주의·알림' 칸의 글도 같은 규칙으로 다시 셉니다." in guide                       # 9.4
    for code in ALL_GONE:
        assert ALL_GONE[code].split("%d")[0] in guide, code
    spec = read_doc("docs", "SPEC.md")
    assert "`plantimg.app.session.screen_mark_warning`" in spec and "`mark_warnings`" in spec
    assert ALL_GONE_ADVICE in spec and "`tests/unit/test_object_marks_screen_recount.py`" in spec
    design = read_doc("docs", "DESIGN.md")
    assert "`fitTableTools`" in design and "3단계 단추의 수를 눈에서 숨김" in design
    decisions = read_doc("docs", "DECISIONS.md")
    head = decisions.index("## 2026-12-22 Phase 10")
    refix2 = decisions.index("### 재수정 2차(독립 재확인의 남은 지적 V2-01 과 새 지적 R-01)", head)
    for n in range(1, 5):
        assert "| G-%d |" % n in decisions[refix2:], n
    assert ALL_GONE_ADVICE == SS.MARK_ALL_EXCLUDED_ADVICE
    assert {k: v for k, v in SS.MARK_ALL_EXCLUDED.items()} == ALL_GONE
