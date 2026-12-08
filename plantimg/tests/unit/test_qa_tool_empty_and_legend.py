"""QA 도구: 사진이 없는 폴더의 안내와 범례 한 문장 한 뜻(3차 검증 지적 TOOL-R3-3)."""
import importlib.util
import io
import os

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _load_tool():
    spec = importlib.util.spec_from_file_location("phase3_qa_empty", os.path.join(ROOT, "tools", "phase3_qa.py"))
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    return tool


def test_empty_folder_says_no_pictures_and_how_to_fix(tmp_path):
    tool = _load_tool()
    src = tmp_path / "빈 입력"
    src.mkdir()
    (src / "메모.txt").write_text("사진 아님", encoding="utf-8")
    out = tmp_path / "결과"
    buf = io.StringIO()
    tool.run(str(src), str(out), stream=buf)
    text = buf.getvalue()
    assert tool.NO_IMAGES_NOTE in text
    assert "찾지 못했습니다" in tool.NO_IMAGES_NOTE
    assert "확인해 주십시오" in tool.NO_IMAGES_NOTE
    for ext in ("jpg", "png", "tif"):
        assert ext in tool.NO_IMAGES_NOTE
    tool.NO_IMAGES_NOTE.encode("cp949")
    # 예전처럼 빈 표 파일은 그대로 씁니다(기존 동작 유지).
    assert (out / tool.SUMMARY_FILE).is_file()
    # 입력 폴더에는 아무것도 쓰지 않습니다.
    assert sorted(os.listdir(src)) == ["메모.txt"]


def test_folder_with_pictures_has_no_empty_note(tmp_path):
    tool = _load_tool()
    src = tmp_path / "입력"
    tool.make_demo_inputs(str(src))
    buf = io.StringIO()
    tool.run(str(src), str(tmp_path / "결과"), stream=buf)
    assert tool.NO_IMAGES_NOTE not in buf.getvalue()


def test_excluded_legend_line_has_one_meaning_per_sentence():
    tool = _load_tool()
    line = [x for x in tool.legend_lines() if "가는 점선 상자" in x]
    assert len(line) == 1
    line = line[0]
    edge, small = tool.EXCLUDED_TAGS["edge"], tool.EXCLUDED_TAGS["small"]
    assert "'%s'는 영상 테두리에 닿아서 뺐습니다." % edge in line
    assert "'%s'은 최소 면적보다 작아서 뺐습니다." % small in line
    assert "닿아서," not in line
