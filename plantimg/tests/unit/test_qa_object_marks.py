"""Phase 10(2026-12-22, P10-3) QA 그림의 뺄 물체 후보 표시: 번호 옆 '△'(모양 다름)·'싸'(싸라기 의심).

계획 P10-3: 물체마다 한 글자, 우선순위 '?'(분리 의심) > '△'(odd_shape) > '싸'(short_piece) > '!'(split·edge). 화면과
QA 그림이 같은 글자(plantimg.qa.mark_for_flags)를 씁니다. 범례: 엔진 알림의 banner('(번호 옆 △)'·'(번호 옆 싸)')가 사진
아래 주의 줄에 들어가 뜻을 설명하고, 주의 줄을 접어도 남습니다. 도구(tools/phase3_qa.py)의 'QA 그림 읽는 법'에도 한 줄이
있습니다. '싸'는 '!'·'?'보다 넓은 글자이므로 알약 크기·자리 규칙(겹치지 않음, 물체를 PILL_MAX_COVER 넘게 가리지 않음)이
그대로 지켜지는지 봅니다. 윤곽은 바꾸지 않습니다(점선은 'split'·'edge'·'split_suspect' 만).
장면은 tests/unit/object_mark_scenes.py 의 합성 장면입니다(실제 사진이 아님).
고치기 전 판(5fafaa3)에서는 'odd_shape'·'short_piece' 를 무시해(번호만 그림) 이 파일의 시험 대부분이 실패합니다.
"""

import importlib.util
import os

import numpy as np
import pytest

from plantimg import qa
from plantimg.api import analyze_image

from . import object_mark_scenes as S

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


@pytest.fixture(scope="module")
def main_scene():
    rgb = S.scene(S.MAIN_KINDS)
    res = analyze_image(rgb, auto=True, recipe="종자", settings={"min_area_px": 50})
    return rgb, res, S.kinds_by_label(res, S.MAIN_KINDS)


def load_tool():
    spec = importlib.util.spec_from_file_location("phase3_qa_object_marks", os.path.join(ROOT, "tools", "phase3_qa.py"))
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    return tool


@pytest.mark.parametrize("flags, mark", [
    ([], ""),
    (["split"], "!"),
    (["edge"], "!"),
    (["short_piece"], "싸"),
    (["split", "short_piece"], "싸"),
    (["odd_shape"], "△"),
    (["short_piece", "odd_shape"], "△"),
    (["edge", "odd_shape", "short_piece"], "△"),
    (["split", "split_suspect", "odd_shape", "short_piece"], "?"),
    (["split", "split_suspect"], "?"),
    (["모르는 표시"], ""),
])
def test_표시_글자는_하나이고_우선순위를_따른다(flags, mark):
    assert qa.mark_for_flags(flags) == mark
    assert qa.mark_for_flags(tuple(flags)) == mark and qa.mark_for_flags(set(flags)) == mark


def test_표시_글자_상수():
    assert (qa.ODD_MARK, qa.SHORT_MARK) == ("△", "싸")
    assert qa.MARK_PRIORITY == ("?", "△", "싸", "!")
    for ch in qa.MARK_PRIORITY:
        ch.encode("cp949")
        assert qa._has_glyph(ch, 600) and qa._drawable(ch, 600) == ch     # Pretendard 에 있음(빈 네모·'?' 아님)


def test_QA_그림의_번호_옆에_새_표시를_붙인다(main_scene):
    rgb, res, kinds = main_scene
    info = {}
    qa.draw_qa(rgb, res["labels"], flags=res["objects"], info=info)
    pills = {t: (r, kind) for t, r, kind in info["pills"]}
    for k, kind in kinds.items():
        want = {"grain": "", "L": "△", "big": "△", "short": "싸", "dust": ""}[kind]
        text = str(k) + want
        assert text in pills, (k, kind, sorted(pills))
        assert pills[text][1] == "number"
    assert not info.get("pills_unplaced")


def test_번호를_쓰지_않으면_표시_글자만_그린다(main_scene):
    rgb, res, kinds = main_scene
    info = {}
    qa.draw_qa(rgb, res["labels"], numbers=False, flags=res["objects"], info=info)
    texts = sorted(t for t, _, kind in info["pills"] if kind == "number")
    assert texts == sorted(["△", "△", "싸"])


def _overlap(a, b):
    ax, ay, aw, ah = a[:4]
    bx, by, bw, bh = b[:4]
    return ax < bx + bw and bx < ax + aw and ay < by + bh and by < ay + ah


def test_싸_알약도_겹치지_않고_물체를_정한_몫보다_가리지_않는다(main_scene):
    rgb, res, kinds = main_scene
    # 모든 물체에 '싸'(가장 넓은 표시)를 붙여 알약이 가장 커지는 경우를 봅니다
    flags = {int(o["label"]): ["short_piece"] for o in res["objects"]}
    info = {}
    qa.draw_qa(rgb, res["labels"], flags=flags, info=info)
    rects = [r for _, r, _ in info["pills"]]
    assert len(rects) == len(flags) and not info.get("pills_unplaced")
    for i in range(len(rects)):
        for j in range(i + 1, len(rects)):
            assert not _overlap(rects[i], rects[j]), (info["pills"][i], info["pills"][j])
    lab = res["labels"]
    for text, (x, y, w, h, _f), _ in info["pills"]:
        k = int(text[:-1])
        area = int(np.count_nonzero(lab == k))
        hidden = int(np.count_nonzero(lab[y:y + h, x:x + w] == k))
        assert hidden <= qa.PILL_MAX_COVER * area + 1e-9, (text, hidden, area)
    # '싸' 알약은 같은 글자 크기의 '!' 알약보다 넓습니다(잉크 기준 크기)
    f = int(info["pills"][0][1][4])
    assert qa._pill_size("12싸", f)[0] > qa._pill_size("12!", f)[0]


def test_새_표시는_윤곽을_바꾸지_않고_알약_자리만_다르다(main_scene):
    rgb, res, kinds = main_scene
    odd = [k for k, v in kinds.items() if v in ("L", "big", "short")]
    plain = qa.draw_qa(rgb, res["labels"], numbers=False, flags={})
    info = {}
    marked = qa.draw_qa(rgb, res["labels"], numbers=False, flags={k: ["odd_shape"] for k in odd}, info=info)
    assert plain.shape == marked.shape
    diff = np.any(plain != marked, axis=2)
    assert diff.any()
    inside = np.zeros_like(diff)
    for _, (x, y, w, h, _f), _ in info["pills"]:
        inside[max(0, y - 1):y + h + 1, max(0, x - 1):x + w + 1] = True
    assert not np.any(diff & ~inside)            # 알약 밖(윤곽 등)은 픽셀까지 같습니다
    # 'split' 은 점선이라 윤곽이 달라집니다(비교용: 새 표시와 다른 규칙임을 확인)
    dashed = qa.draw_qa(rgb, res["labels"], numbers=False, flags={odd[0]: ["split"]}, info={})
    d2 = np.any(plain != dashed, axis=2)
    assert d2.any()


def test_범례는_알림의_banner_가_사진_아래_주의_줄로_쓰고_접어도_남는다(main_scene):
    rgb, res, kinds = main_scene
    banners = [w["banner"] for w in res["warnings"] if w["banner"]]
    lines = [b for b in banners if "번호 옆 △" in b or "번호 옆 싸" in b]
    assert len(lines) == 2
    info = {}
    qa.draw_qa(rgb, res["labels"], flags=res["objects"], banner=banners, info=info)
    assert info.get("notice_drawn", True)
    for text in lines:
        assert qa._explains_mark(5, text)
    # 표시 글자만 있고 '번호 옆' 이 없는 줄도 접을 때 남깁니다(예: 다른 말로 쓴 설명)
    assert qa._explains_mark(5, "싸라기 의심 3개") and qa._explains_mark(5, "모양 다름 △ 2개")
    assert not qa._explains_mark(5, "작은 물체가 많습니다")
    # 주의 줄이 많아 접혀도(주의 NOTICE_BELOW_MAX_CAUTIONS 개 초과) 두 줄은 남습니다
    many = ["주의 %d" % i for i in range(qa.NOTICE_BELOW_MAX_CAUTIONS + 3)] + lines
    plan = qa.notice_plan(rgb.shape, banner=many)
    assert plan["hidden"] > 0                     # 정말 접혔습니다
    shown = "".join(text for _, text in plan["rows"])
    for text in lines:
        assert text.replace(" ", "") in shown.replace(" ", "")


def test_도구의_범례와_남은_알약_세기에_새_표시가_있다():
    tool = load_tool()
    legend = "\n".join(tool.legend_lines())
    assert "번호 옆 '△'·'싸'" in legend and "뺄 물체 후보" in legend and "싸라기" in legend
    legend.encode("cp949")
    counts = tool.unplaced_pill_counts(["12싸", "3△", "4?", "5!", "6", "싸", "테두리"])
    assert counts["numbers"] == 5 and counts["tags"] == [("테두리", 1)] and counts["others"] == [("싸", 1)]
    assert tool.WARNING_NAMES["odd_shape_objects"] == "모양 다름"
    assert tool.WARNING_NAMES["short_pieces"] == "싸라기 의심"


# ---------------------------------------------------------------------------
# 바탕 커밋과 견주는 지문 시험이 빼는 것(tests/unit/thin_scenes.py 의 without_phase10_*)
# ---------------------------------------------------------------------------

def _load_unit_helper(name):
    spec = importlib.util.spec_from_file_location("object_marks_" + name,
                                                  os.path.join(ROOT, "tests", "unit", name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_정조_합성_장면은_표시가_붙고_지문_시험은_그것만_빼고_견준다():
    """계측 선·내보내기 지문 시험(test_qa_measure_lines 등)의 정조 장면은 물체가 10개 이상이라 Phase 10 표시가 붙습니다.
    그 시험들은 바탕 커밋과 견주려고 표시와 알림만 뺍니다. 빼는 것이 그것뿐이고, 빼지 않으면 QA 그림에 보이는지 봅니다."""
    Q = _load_unit_helper("qa_lines_scenes")
    T = Q.T
    rgb, res = Q.paddy(phase10_marks=True)
    marked = {o["label"]: [f for f in o["flags"] if f in T.PHASE10_FLAGS] for o in res["objects"]}
    marked = {k: v for k, v in marked.items() if v}
    codes = [w["code"] for w in res["warnings"]]
    assert set(codes) >= {"odd_shape_objects", "short_pieces"} and marked
    # 빼면 Phase 10 것만 사라지고 나머지(다른 표시·알림·조건)는 그대로
    stripped = T.without_phase10_result(res)
    assert [w["code"] for w in stripped["warnings"]] == [c for c in codes if c not in T.PHASE10_CODES]
    assert [w["code"] for w in stripped["conditions"]["warnings"]] == [c for c in codes if c not in T.PHASE10_CODES]
    for a, b in zip(res["objects"], stripped["objects"]):
        assert b["flags"] == [f for f in a["flags"] if f not in T.PHASE10_FLAGS]
        assert {k: v for k, v in a.items() if k != "flags"} == {k: v for k, v in b.items() if k != "flags"}
    assert any(f in T.PHASE10_FLAGS for o in res["objects"] for f in o["flags"])     # 원본은 그대로
    assert T.without_phase10_result(stripped) == stripped
    # 표시를 빼지 않고 그리면 알약에 '△'·'싸' 가 붙고, 사진 아래 주의 줄에 두 알림의 banner 가 있다
    info = {}
    qa.draw_qa(rgb, res["labels"], flags=res["objects"], excluded=res["excluded"], banner=Q.banner_of(res), info=info)
    texts = [t for t, _, kind in info["pills"] if kind == "number"]
    full = {o["label"]: o["flags"] for o in res["objects"]}
    assert {qa.mark_for_flags(full[k]) for k in marked} == {qa.ODD_MARK, qa.SHORT_MARK}
    for k in marked:
        assert "%d%s" % (k, qa.mark_for_flags(full[k])) in texts
    rows = " ".join(str(r) for r in info.get("notice_rows") or [])
    assert "(번호 옆 △)" in rows and "(번호 옆 싸)" in rows
