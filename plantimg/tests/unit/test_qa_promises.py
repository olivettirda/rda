"""QA 그림 약속 숫자를 값으로 고정합니다(3차 검증 지적 VR3-02).

다른 시험은 qa 의 상수를 읽어 기대값을 만들므로, 상수가 바뀌면 기대값도 함께 바뀌어 약속이 조용히 바뀌는 것을 잡지
못합니다. 여기서는 숫자를 직접 적습니다. 숫자를 바꾸려면 docs/DECISIONS.md 에 적고 이 시험도 함께 고칩니다.
"""

from plantimg import qa


def test_pill_distance_promises():
    assert qa.PILL_MOVE_MAX == 2.0          # 옮긴 알약과 물체 경계 상자 사이 빈칸 ≤ 2 × 알약 높이
    assert qa.PILL_UNDER_MOVE_MAX == 4.0    # 'overlay' 상자에 가린 물체: 상자 바깥까지 + 4 × 알약 높이


def test_below_notice_promises():
    assert qa.NOTICE_BELOW_MAX_CAUTIONS == 12
    assert qa.NOTICE_BELOW_MAX_CATEGORIES == 24
    assert qa.NOTICE_BELOW_LINE_CHARS == 12
    assert qa.NOTICE_BELOW_MIN_LINE_CHARS == 4


def _cautions(n):
    return ["주의 문구 %d번입니다" % (i + 1) for i in range(n)]


def test_twelve_cautions_are_all_written_below():
    plan = qa.notice_plan((3000, 2000), _cautions(12), [], "below")
    assert plan["drawn"]
    assert plan["hidden"] == 0
    texts = " ".join(text for kind, text in plan["rows"])
    for i in range(1, 13):
        assert "주의 문구 %d번입니다" % i in texts


def test_thirteen_cautions_fold_below():
    plan = qa.notice_plan((3000, 2000), _cautions(13), [], "below")
    assert plan["drawn"]
    assert plan["hidden"] >= 1
    assert any("외 %d건" % plan["hidden"] in text for kind, text in plan["rows"])


def test_tool_legend_states_the_same_numbers():
    import importlib.util
    import os

    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    spec = importlib.util.spec_from_file_location("phase3_qa_promises", os.path.join(root, "tools", "phase3_qa.py"))
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    legend = "\n".join(tool.legend_lines())
    assert "알약 높이의 2배 안" in legend
    assert "주의 줄이 12개보다 많으면" in legend
