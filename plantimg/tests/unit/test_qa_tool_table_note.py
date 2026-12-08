"""tools/phase3_qa.py: 화면의 요약 표 바로 위에 '점검 기록' 한 줄(검증 V-06, 사용자 결정 '추천안대로').

V-06: QA 요약 CSV 의 '이상해 보이는 점' 칸(예: '합성 정답 1개와 다름(+40)')은 주의 성격이지만, Phase 3 의 'QA 에서
이상한 점 적기' 기능이고 결과표가 아니라 점검 기록이라 남깁니다. 그 뜻을 화면의 표 머리(표 바로 위)에 한 줄로
적습니다. CSV 의 열 이름·순서는 바꾸지 않습니다(DESIGN 11장: 엑셀 1행은 머리글, 제목·안내 행 없음).
고치기 전 판에는 이 줄(tool.SUMMARY_TABLE_NOTE)이 없어 실패합니다.
"""

import csv
import importlib.util
import io
import os

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# 바꾸기 전 CSV 열(이름과 순서). 이 시험은 이 값이 그대로인지 봅니다.
COLUMNS_BEFORE = [
    "파일", "합성 여부", "레시피", "크기(px)", "dpi", "물체 수", "분리로 생긴 물체 수",
    "뺀 물체 수(테두리·작음)", "걸린 시간(초)", "분석만(초)", "이상해 보이는 점",
]


def load_tool():
    spec = importlib.util.spec_from_file_location("phase3_qa_table_note", os.path.join(ROOT, "tools", "phase3_qa.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


tool = load_tool()


def test_점검_기록_줄의_글():
    note = tool.SUMMARY_TABLE_NOTE
    assert note == "이 표는 QA 점검 기록입니다. 개체별 결과표가 아닙니다."
    note.encode("cp949")
    assert "!" not in note


def test_요약_표_바로_위에_점검_기록_줄이_있고_CSV_열은_그대로(tmp_path):
    src = tmp_path / "입력"
    tool.make_demo_inputs(str(src))
    raw = io.BytesIO()
    stream = io.TextIOWrapper(raw, encoding="cp949", errors="strict", newline="\n")
    out = tmp_path / "결과"
    rows, failures = tool.run(str(src), str(out), stream=stream)
    stream.flush()
    assert failures == [] and len(rows) == 3
    lines = raw.getvalue().decode("cp949").split("\n")
    header = "| " + " | ".join(tool.TABLE_COLUMNS) + " |"
    assert lines.count(header) == 1
    i = lines.index(header)
    assert lines[i - 1] == tool.SUMMARY_TABLE_NOTE              # 표 머리 바로 위
    assert lines.count(tool.SUMMARY_TABLE_NOTE) == 1
    # CSV: 열 이름·순서는 예전 그대로이고, 점검 기록 줄(안내 행)을 넣지 않습니다(1행은 머리글).
    assert tool.COLUMNS == COLUMNS_BEFORE
    with open(out / tool.SUMMARY_FILE, encoding="utf-8-sig", newline="") as f:
        table = list(csv.reader(f))
    assert table[0] == COLUMNS_BEFORE and len(table) == 1 + len(rows)
    assert tool.SUMMARY_TABLE_NOTE not in (out / tool.SUMMARY_FILE).read_bytes().decode("utf-8-sig")


def test_사진이_없는_폴더도_빈_표_위에_점검_기록_줄(tmp_path):
    src = tmp_path / "빈 입력"
    src.mkdir()
    buf = io.StringIO()
    tool.run(str(src), str(tmp_path / "결과"), stream=buf)
    lines = buf.getvalue().split("\n")
    header = "| " + " | ".join(tool.TABLE_COLUMNS) + " |"
    assert lines[lines.index(header) - 1] == tool.SUMMARY_TABLE_NOTE
