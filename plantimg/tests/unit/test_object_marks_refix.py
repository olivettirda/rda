"""Phase 10 재수정(2026-12-22, docs/DECISIONS.md '2026-12-22 Phase 10' 재수정 표): 뺄 물체 후보 알림의 글이 사진 위
글자와 맞는지, 내보낸 QA 그림의 주의 줄이 사용자가 뺀 물체를 빼고 세는지.

독립 검증 지적
  - V1-V1-01·V2-V2-02: 한 물체에는 글자가 하나뿐이라('?' > '△' > '싸' > '!'), 두 표시가 다 붙은 물체나 분리 의심 물체는
    '△'·'싸' 대신 앞 글자가 그려집니다. 그런데 알림 글은 그 물체까지 '번호 옆 '싸' 물체 n개'로 적고, 주의 줄은 사진에
    '싸'가 하나도 없어도 '(번호 옆 싸)'로 끝났습니다.
  - V1-V1-03: 표시가 붙은 물체를 모두 빼고 내보내도 QA 그림 아래 주의 줄이 분석 때 그대로 남았습니다.
  - V1-V1-04: message 의 '물체 넓이 중앙값'은 실제로는 먼지를 뺀 기준 물체의 중앙값입니다.
고친 규칙
  - 수(banner 의 n, message 의 물체 수, details['labels'])는 그 표시(flags)가 붙은 물체 수 그대로입니다(화면 단추 수와 같음,
    계획 P10-4 '그 표시가 있는 물체').
  - 번호 목록은 '번호 옆에 실제로 그려지는 글자'(plantimg.qa.mark_for_flags)로 묶어 적고(details['marks']), banner 끝의
    '(번호 옆 …)' 에는 그 물체들에 실제로 그려지는 글자만 적습니다(그 표시의 글자가 먼저).
  - 내보낸 QA 그림의 두 알림 주의 줄은 사용자가 빼지 않은 물체로 다시 셉니다. 남은 물체가 없으면 그 줄을 쓰지 않습니다.
장면은 합성(tests/unit/object_mark_scenes.py, tests/unit/test_pipeline_warning_text.py 의 세 원 덩어리)입니다.
고치기 전 판(42027e6)에서는 이 파일의 시험 12개 가운데 11개가 실패합니다(분석조건·결과 dict 를 바꾸지 않는다는 시험 하나만 통과).
"""

import os
import re

import pytest

from plantimg import export, pipeline
from plantimg.api import analyze_image
from plantimg.app import session as SS
from plantimg.qa import mark_for_flags

from . import object_mark_scenes as S
from .qa_lines_scenes import export_item
from .test_pipeline_warning_text import SPLIT, cluster_scene, one_meaning_problems, sentences

S600 = 25.4 / 600
CODES = {"odd_shape_objects": "odd_shape", "short_pieces": "short_piece"}
OWN = {"odd_shape_objects": "△", "short_pieces": "싸"}
GROUP = re.compile(r"'([^']+)' 물체 (\d+)개\(번호 ([^)]*)\)")


def run_both():
    return analyze_image(S.both_scene(), auto=True, mm_per_px=S600, recipe="종자", settings={"min_area_px": 50})


def run_cluster():
    rgb, samples = cluster_scene(7, colors={"배경": (40, 80, 200), "낟알": (205, 180, 120)}, body="낟알")
    return analyze_image(rgb, samples, mm_per_px=S600, settings=SPLIT)


def run_main():
    return analyze_image(S.scene(S.MAIN_KINDS), auto=True, recipe="종자", settings={"min_area_px": 50})


def drawn_groups(objects, flag, own):
    """그 표시가 붙은 물체를 실제로 그려지는 글자로 묶은 것(기대값). 그 표시의 글자 묶음이 먼저, 나머지는 '?' > '△' > '싸' > '!'."""
    order = [own] + [m for m in ("?", "△", "싸", "!") if m != own]
    groups = {}
    for o in objects:
        if flag in o["flags"]:
            groups.setdefault(mark_for_flags(o["flags"]), []).append(int(o["label"]))
    return [(m, groups[m]) for m in order if m in groups]


def check_notice(res):
    """두 알림이 있으면: 수는 표시 수, 번호 묶음과 banner 끝의 글자는 실제로 그려지는 글자."""
    seen = 0
    by = {w["code"]: w for w in res["warnings"]}
    for code, flag in CODES.items():
        flagged = [int(o["label"]) for o in res["objects"] if flag in o["flags"]]
        if not flagged:
            assert code not in by
            continue
        seen += 1
        w = by[code]
        want = drawn_groups(res["objects"], flag, OWN[code])
        assert w["details"]["labels"] == flagged
        assert w["details"]["marks"] == [{"mark": m, "labels": ls} for m, ls in want]
        got = [(m, int(n), text) for m, n, text in GROUP.findall(w["message"])]
        assert got == [(m, len(ls), pipeline._number_list(ls)) for m, ls in want], w["message"]
        assert w["message"].startswith("번호 옆 '%s' 물체" % want[0][0])
        assert w["banner"].endswith("(번호 옆 %s)" % "·".join(m for m, _ in want)), w["banner"]
        assert re.search(r" %d개는 " % len(flagged), w["banner"]), w["banner"]
        assert len(w["banner"]) <= pipeline.BANNER_MAX_CHARS and "…" not in w["banner"]
        for text in (w["banner"], w["message"], w["advice"]):
            text.encode("cp949")
            assert "!" not in text
            assert one_meaning_problems(text) == [], text
        assert sentences(w["message"]) <= pipeline.WARNING_MAX_SENTENCES
    return seen


def test_두_표시가_다_붙은_물체는_글에서_실제_글자로_묶는다():
    res = run_both()
    marks = {int(o["label"]): mark_for_flags(o["flags"]) for o in res["objects"]}
    both = [int(o["label"]) for o in res["objects"] if {"odd_shape", "short_piece"} <= set(o["flags"])]
    only_short = [int(o["label"]) for o in res["objects"] if o["flags"] == ["short_piece"]]
    assert len(both) == 1 and len(only_short) == 1 and marks[both[0]] == "△" and marks[only_short[0]] == "싸"
    assert check_notice(res) == 2
    w = {x["code"]: x for x in res["warnings"]}["short_pieces"]
    assert ("번호 옆 '싸' 물체 1개(번호 %d)와 '△' 물체 1개(번호 %d)는" % (only_short[0], both[0])) in w["message"]
    assert w["banner"] == "짧은 물체 2개는 싸라기일 수 있습니다(번호 옆 싸·△)"


def test_싸_가_하나도_그려지지_않으면_주의_줄에_싸_를_적지_않는다():
    """세 원 덩어리 일곱: 짧은 쐐기 조각 일곱은 분리 의심이라 '?' 가 그려집니다(사진에 '싸'가 없음)."""
    res = run_cluster()
    short = [o for o in res["objects"] if "short_piece" in o["flags"]]
    assert len(short) == 7 and {mark_for_flags(o["flags"]) for o in short} == {"?"}
    assert check_notice(res) == 1
    w = {x["code"]: x for x in res["warnings"]}["short_pieces"]
    assert w["banner"] == "짧은 물체 7개는 싸라기일 수 있습니다(번호 옆 ?)"
    assert "싸)" not in w["banner"] and "'싸'" not in w["message"]
    assert w["message"].startswith("번호 옆 '?' 물체 7개(번호 ")


def test_표시가_한_글자로만_그려지면_글은_예전_꼴이다():
    res = run_main()
    assert check_notice(res) == 2
    by = {w["code"]: w for w in res["warnings"]}
    assert by["odd_shape_objects"]["banner"] == "모양이 다른 물체 2개는 낟알이 아닐 수 있습니다(번호 옆 △)"
    assert by["short_pieces"]["banner"] == "짧은 물체 1개는 싸라기일 수 있습니다(번호 옆 싸)"


def test_중앙값은_먼지를_뺀_물체의_것이라고_적는다():
    by = {w["code"]: w for w in run_main()["warnings"]}
    assert "넓이가 먼지를 뺀 물체 넓이 중앙값의 3배를 넘습니다." in by["odd_shape_objects"]["message"]
    assert "최대 지름(Feret)이 먼지를 뺀 물체 최대 지름 중앙값의 0.75배보다 짧습니다." in by["short_pieces"]["message"]


def _fake(groups):
    """[(표시 목록, 개수)] → 가짜 물체 목록(번호 1부터)."""
    out = []
    for flags, n in groups:
        for _ in range(n):
            out.append({"label": len(out) + 1, "flags": list(flags)})
    return out


@pytest.mark.parametrize("code", sorted(CODES))
def test_banner_는_물체가_아주_많고_글자가_셋이어도_40자_안에서_자르지_않는다(code):
    flag = CODES[code]
    objects = _fake([([flag], 4000), (["odd_shape", flag], 3000), (["split", "split_suspect", flag], 2999)])
    banner = pipeline.object_mark_banner(code, objects)
    assert len(banner) <= pipeline.BANNER_MAX_CHARS and "…" not in banner
    assert banner.endswith("(번호 옆 %s)" % "·".join(m for m, _ in drawn_groups(objects, flag, OWN[code])))
    assert " 9999개는 " in banner
    assert pipeline.object_mark_banner(code, _fake([(["split"], 3)])) is None
    assert pipeline.object_mark_banner(code, []) is None


def test_화면_message_는_묶음마다_번호를_모두_적는다():
    """번호가 여섯 개 이상인 묶음이 둘이어도 화면 사본(session.screen_message)은 묶음마다 번호를 모두 적습니다."""
    objects = _fake([(["short_piece"], 7), (["odd_shape", "short_piece"], 6), (["split"], 3)])
    marks = {"odd": [], "short": [(o["label"], 0.5) for o in objects if "short_piece" in o["flags"]],
             "median_solidity": 0.95, "median_area_px": 1000.0, "median_feret": 80.0, "n_reference": 16}
    w = pipeline._short_piece_warning(marks, "px", objects)
    assert "'싸' 물체 7개(번호 1, 2, 3, 4, 5 외 2개)와 '△' 물체 6개(번호 8, 9, 10, 11, 12 외 1개)는" in w["message"]
    screen = SS.screen_message(w["code"], w["message"], w["details"])
    assert "'싸' 물체 7개(번호 1, 2, 3, 4, 5, 6, 7)와 '△' 물체 6개(번호 8, 9, 10, 11, 12, 13)는" in screen
    # 번호가 다섯 개 이하인 묶음뿐이면 그대로
    few = _fake([(["short_piece"], 2), (["odd_shape", "short_piece"], 1)])
    marks["short"] = [(o["label"], 0.5) for o in few]
    w2 = pipeline._short_piece_warning(marks, "px", few)
    assert SS.screen_message(w2["code"], w2["message"], w2["details"]) == w2["message"]


# ---------------------------------------------------------------------------
# 내보낸 QA 그림의 주의 줄(V1-V1-03)
# ---------------------------------------------------------------------------

def qa_lines(res, user_excluded):
    (it,) = export._prepare([export_item(res, user_excluded)])
    return export._qa_banner(it) or []


def test_내보낸_QA_그림의_주의_줄은_뺀_물체를_빼고_센다():
    res = run_both()
    by = {w["code"]: w for w in res["warnings"]}
    flags = {int(o["label"]): o["flags"] for o in res["objects"]}
    both = [k for k, f in flags.items() if {"odd_shape", "short_piece"} <= set(f)]
    only_short = [k for k, f in flags.items() if f == ["short_piece"]]
    # 뺀 물체가 없으면 분석 때의 banner 그대로(예전과 같은 그림)
    assert [x for x in qa_lines(res, []) if "번호 옆" in x] == [by["odd_shape_objects"]["banner"],
                                                                 by["short_pieces"]["banner"]]
    # 두 표시가 다 붙은 물체를 빼면: 모양 다름 줄은 없어지고, 짧은 물체 줄은 남은 하나로 다시 셉니다
    lines = qa_lines(res, both)
    assert not any("모양이 다른" in x for x in lines)
    assert "짧은 물체 1개는 싸라기일 수 있습니다(번호 옆 싸)" in lines
    # 표시가 붙은 물체를 모두 빼면 두 줄 모두 없습니다(다른 주의 줄은 그대로)
    lines = qa_lines(res, both + only_short)
    assert not any("모양이 다른" in x or "짧은 물체" in x for x in lines)
    assert [x for x in qa_lines(res, both + only_short)] == [x for x in qa_lines(res, []) if x not in (
        by["odd_shape_objects"]["banner"], by["short_pieces"]["banner"])]


def test_분석조건과_결과의_알림은_뺀_뒤에도_분석_때_그대로다():
    """분석 기록(conditions['warnings'])과 결과 dict 의 경고는 바꾸지 않습니다(내보낸 QA 그림 줄만 다시 셈)."""
    res = run_both()
    before = [dict(w) for w in res["warnings"]]
    both = [int(o["label"]) for o in res["objects"] if "odd_shape" in o["flags"]]
    qa_lines(res, both)
    assert res["warnings"] == before


# ---------------------------------------------------------------------------
# 화면 권고(V2-V2-04)와 문서(V1-V1-02·V1-V1-03·V1-V1-05, V2-V2-01·V2-V2-03)
# ---------------------------------------------------------------------------

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def read_doc(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return f.read()


@pytest.mark.parametrize("code", sorted(CODES))
def test_화면_권고는_표시로_고르기_단추를_가리킨다(code):
    """맞춤 배율에서는 작은 물체의 번호 알약(과 글자)이 숨고, 글자가 다른 물체도 있으므로 '번호 옆 △ 물체를 확인'이 아니라
    표시가 붙은 물체를 모두 고르는 단추(고른 물체는 틸블루 윤곽)를 가리킵니다. 글 약속(MC-6)은 그대로 지킵니다."""
    text = SS.SCREEN_ADVICE[code]
    assert text.startswith("개체 표 위 [%s] 단추를 누르면 그 물체들이 사진에 틸블루로 보입니다. " % OWN[code]), text
    assert "[빼기]로 빼 주십시오." in text and text.endswith("값은 보정하지 않았습니다.")
    assert "QA" not in text and "!" not in text and "번호 옆" not in text
    text.encode("cp949")
    assert one_meaning_problems(text) == [] and sentences(text) == 3
    # 단추의 기호는 화면의 단추 글과 같습니다
    html = read_doc("plantimg", "app", "static", "index.html")
    flag = CODES[code]
    assert re.search(r'data-flag="%s"[^>]*>\s*<span class="mark-pick-glyph" aria-hidden="true">%s</span>'
                     % (flag, OWN[code]), html), flag


def test_문서는_재수정의_규칙을_적는다():
    guide = read_doc("docs", "사용법.md")
    assert "내보낸 확인 그림의 이 두 줄은 화면에서 뺀 물체를 빼고 다시 셉니다." in guide            # V1-V1-03
    # 재수정 2차(R-01, docs/DECISIONS.md 재수정 2차 표 G-2)에서 화면 '주의·알림' 칸도 다시 세게 바꿨습니다. 예전 기대값은
    # "분석 조건 기록(분석조건.json)과 화면 '주의·알림' 칸의 글은 분석 때 그대로 남습니다" 였습니다. 분석조건.json 은 그대로입니다.
    assert "분석 조건 기록(분석조건.json)의 글은 분석 때 그대로 남습니다" in guide
    assert "화면 '주의·알림' 칸의 글도 같은 규칙으로 다시 셉니다." in guide
    assert "'(번호 옆 싸·△)'" in guide                                                            # V1-V1-01
    assert "깨졌어도 길이가 중앙값의 4분의 3 이상인 알에는 '싸'가 붙지 않습니다." in guide        # V1-V1-02
    assert "단추를 누르면 고른 물체가 틸블루 윤곽으로 보이고 번호도 보입니다." in guide            # V2-V2-04
    assert "먼지를 뺀 물체 넓이 중앙값의 3배" in guide and "먼지를 뺀 물체 최대 지름 중앙값의 0.75배" in guide
    record = read_doc("docs", "검증기록.md")
    assert "SmartGrain 이 그 차이를 무엇으로 세는지 확인하지 못해 견주지 않았습니다" not in record
    assert "이 표시로 찾지 못했습니다" in record
    refs = read_doc("docs", "REFERENCES.md")
    (r2,) = [ln for ln in refs.splitlines() if ln.startswith("| R2 |")]
    assert "제2023-44호(2023.7.3.)" in r2 and "「쌀 등급 및 단백질함량 기준」" in r2 and "원문" in r2
    for part in (("docs", "SPEC.md"), ("docs", "사용법.md"), ("docs", "REFERENCES.md"), ("plantimg", "pipeline.py")):
        assert "단백질 함량 기준" not in read_doc(*part), part
    design = read_doc("docs", "DESIGN.md")
    assert "화면에 든 선택한 물체가 30개를 넘으면" in design                                       # V2-V2-03
    assert "'정의'만 보이고" in design                                                             # V2-V2-01
    spec = read_doc("docs", "SPEC.md")
    assert "`details['marks']`" in spec and "`plantimg.export._result_for_qa`" in spec
    decisions = read_doc("docs", "DECISIONS.md")
    head = decisions.index("## 2026-12-22 Phase 10")
    refix = decisions.index("### 재수정(독립 검증 V1·V2 의 지적 아홉)", head)
    for n in range(1, 10):
        assert "| F-%d |" % n in decisions[refix:], n
