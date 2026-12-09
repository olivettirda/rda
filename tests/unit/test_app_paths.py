"""plantimg/app/paths.py: 붙여 넣은 경로 정리(Windows 규칙), 폴더 훑기, 결과 폴더 이름, SHA-256(PHASE4_PLAN 6·8·13장).

Windows 꼴('D:\\사진\\…', '\\\\서버\\공유\\…')은 flavor='windows'(ntpath 규칙)로 Linux 에서도 시험합니다.
실제 파일 시스템 시험은 한글·공백·괄호가 든 임시 폴더에서 합니다(지금 운영체제).
"""

import datetime
import hashlib
import importlib.util
import os

import pytest

from plantimg.app import paths as P

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
W = "windows"


def load_tool():
    spec = importlib.util.spec_from_file_location("phase3_qa_tool_for_paths",
                                                  os.path.join(ROOT, "tools", "phase3_qa.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ---------------------------------------------------------------------------
# 붙여넣기 글 나누기와 Windows 규칙 정리
# ---------------------------------------------------------------------------

def test_quoted_folder_with_trailing_backslash_inside_quotes():
    # 탐색기 '경로로 복사' 꼴에 사용자가 끝에 \ 를 더한 경우: "D:\사진\2026 현미 (1차)\"
    text = '"D:\\사진\\2026 현미 (1차)\\"'
    assert P.split_pasted(text) == ["D:\\사진\\2026 현미 (1차)\\"]
    assert P.clean_pasted_paths(text, W) == ["D:\\사진\\2026 현미 (1차)"]


def test_unc_share_paths_keep_share_root():
    assert P.clean_pasted_paths("\\\\서버\\공유\\사진\\현미 (1차)\\", W) == ["\\\\서버\\공유\\사진\\현미 (1차)"]
    assert P.normalize_path("\\\\서버\\공유\\", W) == "\\\\서버\\공유\\"
    assert P.normalize_path("//서버/공유/사진/", W) == "\\\\서버\\공유\\사진"
    assert P.is_absolute("\\\\서버\\공유\\사진", W)
    assert not P.is_absolute("\\\\서버", W)


def test_trailing_backslash_and_separators():
    assert P.normalize_path("D:\\사진\\폴더\\", W) == "D:\\사진\\폴더"
    assert P.normalize_path("D:/사진//a/../b/", W) == "D:\\사진\\b"
    assert P.normalize_path("d:\\", W) == "D:\\"
    assert P.normalize_path("D:", W) == "D:\\"
    assert P.normalize_path("  D:\\사진\\a.tif  ", W) == "D:\\사진\\a.tif"
    assert P.normalize_path("\\\\?\\D:\\긴 경로\\", W) == "\\\\?\\D:\\긴 경로"


def test_multiline_paste_crlf_spaces_quotes_and_invisible_marks():
    text = ('  "D:\\사진\\현미_01.tif"  \r\n'
            '\r\n'
            '\u202aD:\\사진\\현미_02.TIF\n'                 # 속성 창에서 복사하면 앞에 붙는 보이지 않는 글자
            '"D:\\a b\\x.tif" "D:\\c\\y.tif"\n'            # 한 줄에 따옴표 경로 둘
            '"D:\\사진"\\현미.tif\n'                        # 바로 붙은 조각은 이어 붙임
            'D:\\사진\\2026 현미 (1차)\\\n'                 # 따옴표 없는 경로 안의 빈칸은 나누지 않음
            "'D:\\작은따옴표\\a.png'\n"
            'D:\\c d\\y.tif "D:\\e\\z.tif"\n')
    assert P.clean_pasted_paths(text, W) == [
        "D:\\사진\\현미_01.tif",
        "D:\\사진\\현미_02.TIF",
        "D:\\a b\\x.tif",
        "D:\\c\\y.tif",
        "D:\\사진\\현미.tif",
        "D:\\사진\\2026 현미 (1차)",
        "D:\\작은따옴표\\a.png",
        "D:\\c d\\y.tif",
        "D:\\e\\z.tif",
    ]


def test_unclosed_quote_and_empty_text():
    assert P.clean_pasted_paths('"D:\\사진\\폴더', W) == ["D:\\사진\\폴더"]
    assert P.split_pasted("") == [] and P.split_pasted(None) == [] and P.split_pasted(' \n "" \r\n') == []
    with pytest.raises(ValueError):
        P.split_pasted(b"D:\\a")


def test_file_url_is_turned_into_path():
    assert P.clean_pasted_paths("file:///D:/%EC%82%AC%EC%A7%84/a%20b%20(1).tif", W) == ["D:\\사진\\a b (1).tif"]
    assert P.clean_pasted_paths("file://서버/공유/a.tif", W) == ["\\\\서버\\공유\\a.tif"]


def test_same_file_is_kept_once_ignoring_case_on_windows():
    text = "D:\\사진\\Hyeonmi_01.TIF\nd:/사진/hyeonmi_01.tif\n\"D:\\사진\\HYEONMI_01.tif\"\n"
    assert P.clean_pasted_paths(text, W) == ["D:\\사진\\Hyeonmi_01.TIF"]
    assert P.same_file_key("D:\\사진\\A.tif", W) == P.same_file_key("d:/사진/a.TIF", W)
    # posix 는 대소문자를 가립니다.
    assert P.clean_pasted_paths("/a/A.tif\n/a/a.tif", "posix") == ["/a/A.tif", "/a/a.tif"]
    assert P.clean_pasted_paths("/a/b/\n/a//b", "posix") == ["/a/b"]


def test_absolute_rules_do_not_depend_on_python_version():
    assert P.is_absolute("D:\\사진", W)
    assert not P.is_absolute("D:사진", W)          # 드라이브 안 상대 경로
    assert not P.is_absolute("\\사진", W)          # 드라이브 없는 뿌리(파이썬 3.13 과 3.11 의 ntpath.isabs 가 다름)
    assert not P.is_absolute("사진\\a.tif", W)
    assert P.is_absolute("/home/a", "posix") and not P.is_absolute("a/b", "posix")
    with pytest.raises(ValueError):
        P.normalize_path("D:\\a", "mac")


def test_natural_sort_numbers_by_value():
    names = ["현미_10.tif", "현미_2.tif", "현미_1.tif", "현미_01.tif", "현미_100.tif", "B2.png", "b10.png", "a.png"]
    assert P.natural_sorted(names) == ["a.png", "B2.png", "b10.png", "현미_01.tif", "현미_1.tif", "현미_2.tif",
                                       "현미_10.tif", "현미_100.tif"]
    assert P.natural_sorted(["9", "10", "1a", "a1"]) == ["1a", "9", "10", "a1"]


def test_image_extensions_ignore_case():
    for name in ("a.png", "a.TIF", "a.Tiff", "a.JPG", "a.jpeg", "a.BMP"):
        assert P.is_image_name(name), name
    for name in ("a.txt", "a.gif", "a.tif.bak", "a", "a.webp"):
        assert not P.is_image_name(name), name
    assert P.IMAGE_EXTENSIONS == (".png", ".tif", ".tiff", ".jpg", ".jpeg", ".bmp")


# ---------------------------------------------------------------------------
# 실제 폴더(한글·공백·괄호)
# ---------------------------------------------------------------------------

def make_tree(base):
    """한글·공백·괄호 폴더에 사진·사진 아닌 것·하위 폴더를 만듭니다. 내용은 사진이 아니어도 됩니다(읽지 않음)."""
    folder = base / "시범 사진 (합성)" / "2026 현미 (1차)"
    folder.mkdir(parents=True)
    for name in ("현미_10.tif", "현미_2.TIF", "현미_1.png", "낟알 (복사본).jpg", "메모.txt", "._현미_3.tif"):
        (folder / name).write_bytes(name.encode("utf-8"))
    sub = folder / "하위 폴더"
    sub.mkdir()
    (sub / "숨은_사진.tif").write_bytes(b"x")
    return folder


def snapshot(folder):
    out = {}
    for dirpath, dirnames, filenames in os.walk(folder):
        for name in filenames:
            full = os.path.join(dirpath, name)
            st = os.stat(full)
            out[full] = (st.st_size, st.st_mtime_ns)
        out[dirpath] = sorted(dirnames + filenames)
    return out


def test_folder_scan_non_recursive_natural_order_and_reasons(tmp_path):
    folder = make_tree(tmp_path)
    before = snapshot(tmp_path)
    images, skipped = P.list_folder_images(str(folder), results_dir=str(tmp_path / "results"))
    assert [os.path.basename(p) for p in images] == ["낟알 (복사본).jpg", "현미_1.png", "현미_2.TIF", "현미_10.tif"]
    codes = {s["name"]: s["code"] for s in skipped}
    assert codes == {"메모.txt": "not_image", "하위 폴더": "subfolder", "._현미_3.tif": "hidden"}
    for s in skipped:
        assert s["reason"].endswith("다.") and "!" not in s["reason"] + s["advice"]
        assert s["path"].startswith(str(folder))
    assert snapshot(tmp_path) == before          # 원본 폴더에 아무것도 쓰지 않음


def test_open_pasted_with_quotes_trailing_slash_and_duplicates(tmp_path):
    folder = make_tree(tmp_path)
    one = folder / "현미_2.TIF"
    text = '"%s%s"\r\n  %s  \n"%s"\n%s\n' % (folder, os.sep, one, folder / "없는 파일.tif", folder / "메모.txt")
    out = P.open_pasted(text, results_dir=str(tmp_path / "results"))
    assert out["pieces"][0] == str(folder)
    names = [e["name"] for e in out["images"]]
    assert names == ["낟알 (복사본).jpg", "현미_1.png", "현미_2.TIF", "현미_10.tif"]   # 같은 파일은 한 번
    entry = out["images"][2]
    assert entry["path"] == str(one) and entry["folder"] == str(folder) and entry["key"] == P.same_file_key(str(one))
    codes = [(s["name"], s["code"]) for s in out["skipped"]]
    assert ("현미_2.TIF", "duplicate") in codes
    assert ("없는 파일.tif", "not_found") in codes
    assert ("메모.txt", "not_image") in codes
    nf = [s for s in out["skipped"] if s["code"] == "not_found"][0]
    assert nf["reason"] + " " + nf["advice"] == "이 경로에 파일이나 폴더가 없습니다. 경로를 다시 확인해 주십시오."


def test_already_open_and_relative_paths(tmp_path):
    folder = make_tree(tmp_path)
    first = P.collect_images([str(folder)], results_dir=None)
    known = {e["key"] for e in first["images"][:2]}
    again = P.collect_images([str(folder), "사진\\상대 경로.tif"], results_dir=None, known_keys=known)
    assert len(again["images"]) == 2
    codes = [s["code"] for s in again["skipped"]]
    assert codes.count("already_open") == 2 and "not_absolute" in codes


def test_photos_inside_results_are_not_opened(tmp_path):
    results = tmp_path / "results"
    inner = results / "20261209_150000_종자_형태" / "QA"
    inner.mkdir(parents=True)
    (inner / "현미_01_QA.jpg").write_bytes(b"x")
    out = P.collect_images([str(inner), str(inner / "현미_01_QA.jpg"), str(results)], results_dir=str(results))
    assert out["images"] == []
    assert [s["code"] for s in out["skipped"]] == ["in_results", "in_results", "in_results"]
    # 기본값은 프로젝트의 results 폴더입니다.
    assert P.DEFAULT_RESULTS_DIR == os.path.join(ROOT, "results")


def test_folder_without_photos_uses_phase3_tool_note(tmp_path):
    empty = tmp_path / "빈 폴더 (사진 없음)"
    empty.mkdir()
    (empty / "메모.txt").write_text("x", encoding="utf-8")
    out = P.collect_images([str(empty)], results_dir=None)
    assert out["images"] == []
    last = out["skipped"][-1]
    assert last["code"] == "no_images" and last["path"] == str(empty)
    tool = load_tool()
    assert P.NO_IMAGES_NOTE == tool.NO_IMAGES_NOTE
    assert last["reason"] + " " + last["advice"] == tool.NO_IMAGES_NOTE


def test_empty_paste_gives_no_pieces():
    out = P.open_pasted("  \r\n  ")
    assert out == {"images": [], "skipped": [], "pieces": []}
    assert P.EMPTY_TEXT_MESSAGE.endswith("다.") and P.EMPTY_TEXT_ADVICE.endswith("십시오.")


def test_skip_texts_follow_wording_rules():
    for code, (reason, advice) in P.SKIP_TEXT.items():
        assert reason.endswith("다."), code
        assert advice == "" or advice.endswith("십시오."), code
        assert "!" not in reason + advice


# ---------------------------------------------------------------------------
# 결과 폴더 이름과 SHA-256
# ---------------------------------------------------------------------------

def test_result_folder_name_rule():
    now = datetime.datetime(2026, 12, 9, 15, 30, 5)
    assert P.result_folder_name("종자 형태", now) == "20261209_153005_종자_형태"
    assert P.result_folder_name("종자 형태", now, taken=["20261209_153005_종자_형태"]) == "20261209_153005_종자_형태_2"
    assert P.result_folder_name("종자 형태", now, taken=["20261209_153005_종자_형태", "20261209_153005_종자_형태_2"]) \
        == "20261209_153005_종자_형태_3"
    assert P.result_folder_name("a:b/c?.", now) == "20261209_153005_a_b_c_"
    with pytest.raises(ValueError):
        P.result_folder_name("  ", now)
    with pytest.raises(ValueError):
        P.result_folder_name("종자", "2026")


def test_result_folder_name_matches_export_module_when_present():
    export = pytest.importorskip("plantimg.export")
    if not hasattr(export, "export_folder_name"):
        pytest.skip("plantimg.export.export_folder_name 이 아직 없습니다.")
    now = datetime.datetime(2026, 12, 9, 15, 30, 5)
    for name in ("종자 형태", "잎 색 (1차)", "a:b/c?.", " 줄기  단면 "):
        assert P.result_folder_name(name, now) == export.export_folder_name(name, now), name


def test_make_result_folder_adds_suffix_in_same_second(tmp_path):
    now = datetime.datetime(2026, 12, 9, 15, 30, 5)
    root = tmp_path / "결과 (시험)"
    a, an = P.make_result_folder(str(root), "종자 형태", now)
    b, bn = P.make_result_folder(str(root), "종자 형태", now)
    assert an == "20261209_153005_종자_형태" and bn == "20261209_153005_종자_형태_2"
    assert os.path.isdir(a) and os.path.isdir(b) and os.path.dirname(a) == str(root)


@pytest.mark.parametrize("chunk", [1, 7, 4096, 1 << 20])
def test_sha256_matches_hashlib_in_korean_path(tmp_path, chunk):
    path = tmp_path / "한글 폴더 (1)" / "현미 01.tif"
    path.parent.mkdir()
    data = bytes(range(256)) * 41 + b"end"
    path.write_bytes(data)
    assert P.sha256_file(str(path), chunk_size=chunk) == hashlib.sha256(data).hexdigest()
    assert path.read_bytes() == data


def test_sha256_errors(tmp_path):
    with pytest.raises(OSError):
        P.sha256_file(str(tmp_path / "없음.tif"))
    with pytest.raises(ValueError):
        P.sha256_file(str(tmp_path), chunk_size=0)
