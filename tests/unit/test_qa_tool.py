"""tools/phase3_qa.py: 사진마다 QA 그림과 표를 만드는 도구.

작은 합성 폴더(한글 이름)로 끝까지 돌려 봅니다. 기대 개수는 장면을 만들 때 아는 정답입니다.
주의(analyze_image 의 경고)는 화면(표준 출력)과 QA 그림에만 보이고 CSV 에는 쓰지 않습니다(CLAUDE.md,
docs/DESIGN.md 6장 '주의'·11장). 합성 시범 잎(300 dpi)의 잡티는 최소 면적 기본값(DEFAULT_MIN_AREA_MM2)의
절반 이하라 물체로 남지 않아야 합니다(검증 지적 F2).
사진·폴더 이름에 cp949 밖 글자(이모지)가 있어도 cp949 표준 출력에서 멈추지 않고, 화면에만 '?' 로 적습니다
(검증 지적 V-03).
"""

import csv
import importlib.util
import io
import os

import numpy as np
import pytest

from plantimg.api import read_image, write_image
from plantimg.pipeline import DEFAULT_MIN_AREA_MM2, NO_SCALE_BANNER, analyze_image
from plantimg.scale import mm_per_px_from_dpi

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def load_tool():
    spec = importlib.util.spec_from_file_location("phase3_qa_tool", os.path.join(ROOT, "tools", "phase3_qa.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


tool = load_tool()


def grains_image():
    """검정 바탕에 떨어진 낟알 셋과 맞닿은 쌍 하나, 테두리에 닿은 낟알 하나(정답: 물체 5, 분리 2, 테두리 1)."""
    h, w = 240, 420
    rgb = np.full((h, w, 3), 10, dtype=np.uint8)
    yy, xx = np.mgrid[0:h, 0:w]

    def ell(cx, cy, a, b, vertical=False):
        x = xx + 0.5 - cx
        y = yy + 0.5 - cy
        if vertical:
            x, y = y, x
        return (x / a) ** 2 + (y / b) ** 2 <= 1.0

    m = ell(60, 60, 40, 20) | ell(180, 60, 40, 20) | ell(60, 170, 40, 20)
    m |= ell(250, 150, 40, 20, True) | ell(250 + 37, 150, 40, 20, True)
    m |= ell(400, 60, 40, 20)                    # 오른쪽 변에 닿음
    rgb[m] = (196, 160, 104)
    return rgb


def test_odd_points_rules():
    assert tool.odd_points(0, 0, 0, 100) == ["물체 0개"]
    assert any("30 %" in s for s in tool.odd_points(1, 0, 31, 100))
    assert tool.odd_points(1, 0, 30, 100) == []                 # 정확히 30 % 는 넘지 않음
    assert any("절반 이상" in s for s in tool.odd_points(4, 2, 1, 100))
    assert tool.odd_points(5, 2, 1, 100) == []
    truth = {"n_objects": 3, "n_split_objects": 0, "object_area_px": 100}
    odd = tool.odd_points(4, 0, 10, 1000, object_area_sum=100, truth=truth)
    assert odd == ["합성 정답 3개와 다름(+1)"]
    odd = tool.odd_points(3, 0, 10, 1000, object_area_sum=94, truth=truth)
    assert len(odd) == 1 and "-6.0 %" in odd[0]
    assert tool.odd_points(3, 0, 10, 1000, object_area_sum=95, truth=truth) == []   # 5 % 이내


def test_run_on_folder(tmp_path):
    src = tmp_path / "입력 사진"
    out = tmp_path / "결과" / "phase3_QA"
    src.mkdir()
    write_image(str(src / "낟알 1.png"), grains_image())
    (src / "깨진 파일.png").write_bytes(b"\x89PNG\r\n\x1a\nnot really")
    (src / "메모.txt").write_text("영상 아님", encoding="utf-8")
    before = sorted((p.name, p.stat().st_size) for p in src.iterdir())

    stream = io.StringIO()
    rows, failures = tool.run(str(src), str(out), recipe="종자", split=True, stream=stream)
    text = stream.getvalue()

    # 입력 폴더는 그대로
    assert sorted((p.name, p.stat().st_size) for p in src.iterdir()) == before
    # 깨진 파일은 실패 목록으로, 나머지는 계속
    assert [name for name, _ in failures] == ["깨진 파일.png"]
    assert "실패한 사진 1장" in text
    assert len(rows) == 1
    row = rows[0]
    assert row["파일"] == "낟알 1.png" and row["합성 여부"] == "아니오"
    assert row["크기(px)"] == "420×240" and row["dpi"] == "없음(px 단위)"
    assert row["물체 수"] == 5 and row["분리로 생긴 물체 수"] == 2
    assert row["뺀 물체 수(테두리·작음)"] == "1(테두리 1, 작음 0)"     # QA 그림의 알약 글자와 같은 말
    # dpi 가 없는 사진: 주의 '축척 없음' 은 화면(표준 출력의 표 '주의' 칸, 사진별 설명 줄)에만 있습니다.
    assert row["주의"] == "축척 없음"
    assert row["이상해 보이는 점"] == ""
    assert "    주의 - 축척 없음: 축척이 없어 길이·면적을 px 단위로 냈습니다." in text
    assert "      권고: dpi나 자로 축척을 정하면 mm 단위로 냅니다." in text
    header = [c.strip() for c in text.split("| 파일 |", 1)[1].split("\n", 1)[0].split("|")[:-1]]
    assert ["파일"] + header == tool.TABLE_COLUMNS == tool.COLUMNS + ["주의"]
    assert "| 낟알 1.png |" in text and text.count("| 축척 없음 |") == 1
    # QA 그림과 표
    qa = read_image(str(out / "낟알 1_QA.jpg"))
    assert qa.shape == (240, 420, 3)
    raw = (out / "phase3_summary.csv").read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf")
    with open(out / "phase3_summary.csv", encoding="utf-8-sig", newline="") as f:
        table = list(csv.DictReader(f))
    assert list(table[0].keys()) == tool.COLUMNS
    assert table[0]["물체 수"] == "5"
    assert table[0]["뺀 물체 수(테두리·작음)"] == "1(테두리 1, 작음 0)"
    # CSV(산출 파일)에는 주의를 쓰지 않습니다(DESIGN 6·11장).
    text_csv = raw.decode("utf-8-sig")
    for word in ("주의", "축척 없음", "no_scale", "px 단위로 냈습니다", NO_SCALE_BANNER):
        assert word not in text_csv


def test_refuses_output_inside_input(tmp_path):
    src = tmp_path / "in"
    src.mkdir()
    with pytest.raises(SystemExit):
        tool.run(str(src), str(src / "QA"), stream=io.StringIO())


def test_console_is_cp949_and_has_no_old_colour_words(tmp_path):
    """한국어 Windows 콘솔(cp949)로 내보내도 깨지지 않고, 범례가 새 그림 규칙(DESIGN 2.4)의 말을 씁니다."""
    src = tmp_path / "입력"
    src.mkdir()
    write_image(str(src / "낟알 1.png"), grains_image())          # dpi 없음 → 주의 '축척 없음'
    raw = io.BytesIO()
    stream = io.TextIOWrapper(raw, encoding="cp949", errors="strict", newline="\n")
    rows, failures = tool.run(str(src), str(tmp_path / "결과"), recipe="종자", split=True, stream=stream)
    stream.flush()
    assert failures == [] and len(rows) == 1
    text = raw.getvalue().decode("cp949")
    assert "주의 - 축척 없음" in text
    # 범례: 흰 실선 = 잰 물체, 흰·검 점선 + '!' = 주의 물체, '?' = 분리 의심, 가는 점선 + '테두리'·'작음' = 뺀 물체,
    # 왼쪽 위 '주의' 줄과 범주 이름, 접은 줄 '외 N건'.
    for line in tool.legend_lines():
        assert line in text
    legend = "\n".join(tool.legend_lines())
    for words in ("흰 실선", "잰 물체", "흰·검 점선 + 번호 옆 '!'", "주의 물체", "번호 옆 '?'", "분리 의심",
                  "가는 점선", "'테두리'", "'작음'", "뺀 물체", "왼쪽 위 상자", "'주의' 라벨", "범주 이름", "'외 N건'"):
        assert words in legend, words
    # 예전 색 이름·영문 주의 줄·예전 접기 표시는 남아 있지 않습니다.
    for old in ("하늘색", "자홍", "주황", "노란", "노랑", "빨강", "회색 점선", "NO SCALE", "...(+N)", "(255, 255, 255)"):
        assert old not in text, old
    # 느낌표는 표시 기호 '!' 를 가리킬 때만 씁니다(DESIGN 7장).
    assert "!" not in text.replace("'!'", "")


# 검증 지적 V-03: 사진·폴더 이름에 cp949 밖 글자(이모지)가 있으면 cp949 표준 출력에서 UnicodeEncodeError 로
# 멈추고 표(CSV)가 만들어지지 않았습니다. 화면에는 그 글자를 '?' 로 적고, 실제 파일 경로·CSV 의 '파일' 칸·QA 그림
# 파일 이름은 원래 이름 그대로 둡니다. 계측값은 이름과 상관없이 같아야 합니다.
EMOJI_PHOTO = "낟알\U0001f33e.png"          # 낟알🌾.png
EMOJI_FOLDER = "입력 폴더\U0001f331"        # 입력 폴더🌱


def _check_emoji_outputs(out, rows_or_none=None):
    """결과 폴더의 QA 그림(원래 이름)과 CSV('파일' 칸 원래 이름, 계측 칸)를 확인합니다."""
    qa = read_image(str(out / ("낟알\U0001f33e_QA.jpg")))
    assert qa.shape == (240, 420, 3)
    raw = (out / "phase3_summary.csv").read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf")
    with open(out / "phase3_summary.csv", encoding="utf-8-sig", newline="") as f:
        table = list(csv.DictReader(f))
    assert len(table) == 1
    assert table[0]["파일"] == EMOJI_PHOTO
    assert (table[0]["물체 수"], table[0]["분리로 생긴 물체 수"]) == ("5", "2")
    assert table[0]["뺀 물체 수(테두리·작음)"] == "1(테두리 1, 작음 0)"


def test_emoji_file_name_does_not_stop_cp949_console(tmp_path):
    """V-03 회귀(함수 경로): cp949 strict 표준 출력으로 내보내도 멈추지 않고 표·CSV·QA 그림이 모두 나옵니다."""
    src = tmp_path / EMOJI_FOLDER
    src.mkdir()
    write_image(str(src / EMOJI_PHOTO), grains_image())          # dpi 없음 → 주의 '축척 없음'
    out = tmp_path / "결과\U0001f33e"
    raw = io.BytesIO()
    stream = io.TextIOWrapper(raw, encoding="cp949", errors="strict", newline="\n")
    rows, failures = tool.run(str(src), str(out), recipe="종자", split=True, stream=stream)
    stream.flush()
    assert failures == [] and len(rows) == 1
    # 표의 줄(rows)과 CSV 는 원래 이름을 그대로 씁니다.
    assert rows[0]["파일"] == EMOJI_PHOTO
    assert (rows[0]["물체 수"], rows[0]["분리로 생긴 물체 수"]) == (5, 2)
    _check_emoji_outputs(out)
    # 화면(표준 출력)은 cp949 로 읽히고, 이모지 자리는 '?' 입니다.
    text = raw.getvalue().decode("cp949")
    assert "\U0001f33e" not in text and "\U0001f331" not in text
    assert "  낟알?.png → 낟알?_QA.jpg (물체 5개," in text
    assert "| 낟알?.png |" in text
    assert "입력 폴더?" in text and "결과?" in text
    assert "주의 - 축척 없음" in text
    assert tool.CONSOLE_REPLACED_NOTE in text
    # 같은 사진을 보통 이름으로 돌린 결과와 계측 칸이 같습니다(이름 때문에 값이 바뀌지 않음).
    plain = tmp_path / "보통 이름"
    plain.mkdir()
    write_image(str(plain / "낟알.png"), grains_image())
    rows_plain, _ = tool.run(str(plain), str(tmp_path / "보통 결과"), recipe="종자", split=True,
                             stream=io.StringIO())
    skip = {"파일", "걸린 시간(초)", "분석만(초)"}
    assert {k: v for k, v in rows[0].items() if k not in skip} == \
        {k: v for k, v in rows_plain[0].items() if k not in skip}


def test_emoji_names_in_failure_list_and_stop_message(tmp_path):
    """V-03 회귀: 실패 목록의 이모지 이름도 cp949 화면에서 멈추지 않습니다. 실패 목록(failures)은 원래 이름입니다.
    입력 폴더가 없을 때 멈춤 글(SystemExit)도 cp949 로 인코딩됩니다."""
    src = tmp_path / "입력"
    src.mkdir()
    write_image(str(src / "낟알 1.png"), grains_image())
    (src / "깨진\U0001f33e.png").write_bytes(b"\x89PNG\r\n\x1a\nnot really")
    raw = io.BytesIO()
    stream = io.TextIOWrapper(raw, encoding="cp949", errors="strict", newline="\n")
    rows, failures = tool.run(str(src), str(tmp_path / "결과"), recipe="종자", split=True, stream=stream)
    stream.flush()
    assert len(rows) == 1 and [name for name, _ in failures] == ["깨진\U0001f33e.png"]
    text = raw.getvalue().decode("cp949")
    assert "실패한 사진 1장" in text and "  - 깨진?.png: " in text
    assert text.rstrip("\n").endswith(tool.CONSOLE_REPLACED_NOTE)
    with pytest.raises(SystemExit) as info:
        tool.run(str(tmp_path / "없는 폴더\U0001f33e"), str(tmp_path / "결과2"), stream=io.StringIO())
    message = str(info.value)
    message.encode("cp949")
    assert "없는 폴더?" in message and "입력 폴더가 없습니다" in message


def test_plain_names_do_not_get_replacement_note(tmp_path):
    """이름이 모두 cp949 안의 글자이면 '?' 바꿈 안내 줄을 쓰지 않습니다."""
    src = tmp_path / "입력"
    src.mkdir()
    write_image(str(src / "낟알 1.png"), grains_image())
    stream = io.StringIO()
    tool.run(str(src), str(tmp_path / "결과"), recipe="종자", split=True, stream=stream)
    text = stream.getvalue()
    assert tool.CONSOLE_REPLACED_NOTE not in text
    assert "| 낟알 1.png |" in text


def test_emoji_file_name_cli_with_cp949_strict_stdout(tmp_path):
    """V-03 회귀(명령줄 경로): 검증 재현과 같이 PYTHONIOENCODING=cp949:strict 로 도구를 돌리면 끝 상태 0 이고
    표준 출력은 cp949 로 읽히며, phase3_summary.csv 와 QA 그림이 원래 이름으로 만들어집니다."""
    import subprocess
    import sys

    src = tmp_path / EMOJI_FOLDER
    src.mkdir()
    write_image(str(src / EMOJI_PHOTO), grains_image())
    out = tmp_path / "결과"
    env = dict(os.environ, PYTHONIOENCODING="cp949:strict")
    env.pop("PYTHONUTF8", None)
    proc = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "phase3_qa.py"), str(src), "--out", str(out)],
                          env=env, capture_output=True, timeout=300)
    assert proc.returncode == 0, proc.stderr.decode("cp949", "replace")
    assert b"UnicodeEncodeError" not in proc.stderr
    text = proc.stdout.decode("cp949")
    assert "  낟알?.png → 낟알?_QA.jpg (물체 5개," in text and "| 낟알?.png |" in text
    assert tool.CONSOLE_REPLACED_NOTE in text
    _check_emoji_outputs(out)


def test_console_text_rules():
    """console_text: cp949 로 인코딩되지 않는 글자만 '?' 로 바꾸고, 나머지 글은 그대로 둡니다."""
    assert tool.CONSOLE_ENCODING == "cp949" and tool.CONSOLE_REPLACEMENT == "?"
    # 도구가 쓰는 기호(→ × ※ · ² %)와 한글은 그대로 둡니다.
    same = "  낟알 1.png → 낟알 1_QA.jpg (물체 5개, 0.12초) 420×240 ※ 테두리·작음 mm² 30 %"
    assert tool.console_text(same) == same
    # 이모지와 짝 없는 대리 문자(리눅스에서 디코딩되지 않은 파일 이름 바이트)는 '?' 로 바꿉니다.
    assert tool.console_text("낟알\U0001f33e.png") == "낟알?.png"
    assert tool.console_text("a\udce4b") == "a?b"
    # 맥에서 온 파일 이름(한글 자모가 풀어진 NFD)은 합쳐서(NFC) 적습니다. '?' 로 바꾸지 않습니다.
    import unicodedata
    nfd = unicodedata.normalize("NFD", "낟알.png")
    assert nfd != "낟알.png"
    assert tool.console_text(nfd) == "낟알.png"
    # 내보낼 곳의 글자표가 더 좁으면(예: ascii) 그 글자표에 없는 글자도 '?' 로 바꿔 멈추지 않게 합니다.
    assert tool.console_text("낟알 1.png", encoding="ascii") == "?? 1.png"
    assert tool.console_text("낟알 1.png", encoding="utf-8") == "낟알 1.png"
    assert tool.console_text("낟알 1.png", encoding="알 수 없는 글자표") == "낟알 1.png"
    assert tool.console_text(5) == "5"
    # 안내 줄 자체도 cp949 로 인코딩됩니다(느낌표·이모지 없음).
    tool.CONSOLE_REPLACED_NOTE.encode("cp949")
    assert "!" not in tool.CONSOLE_REPLACED_NOTE


def test_demo_leaf_has_four_leaves_and_nothing_odd(tmp_path):
    """검증 지적 F2 회귀: 최소 면적 기본값이 mm² 로 바뀐 뒤(사용자 결정 D4, 300 dpi 문턱 12.5 px) 시범 잎의 잡티가
    물체로 남아 '합성 정답 4개와 다름(+2)' 이 나왔습니다. 잡티는 기본 문턱의 절반 이하여야 하고, 잡티 제거로
    빠져야 합니다(보이지 않게 만든 것이 아님). 현미 시범(600 dpi, 40개)의 결과는 그대로여야 합니다."""
    folder = tool.make_demo_inputs(str(tmp_path / "시범 입력"))
    rows, failures = tool.run(folder, str(tmp_path / "결과"), stream=io.StringIO())
    assert failures == []
    by_name = {r["파일"]: r for r in rows}
    leaf = by_name["합성_잎_흰배경_300dpi.png"]
    assert leaf["물체 수"] == 4
    assert leaf["이상해 보이는 점"] == "" and leaf["주의"] == ""
    assert leaf["뺀 물체 수(테두리·작음)"] == "0(테두리 0, 작음 0)"
    seed = by_name["합성_현미_검정배경_600dpi.png"]
    assert (seed["물체 수"], seed["분리로 생긴 물체 수"]) == (40, 7)
    assert seed["뺀 물체 수(테두리·작음)"] == "3(테두리 3, 작음 0)" and seed["이상해 보이는 점"] == ""

    # 잡티 설계: 넓이가 그 dpi 의 기본 문턱(DEFAULT_MIN_AREA_MM2 에서 계산)의 절반 이하
    rgb, truth = tool.make_leaf_scan()
    threshold = DEFAULT_MIN_AREA_MM2 / (25.4 / truth["dpi"]) ** 2
    assert truth["dpi"] == 300 and abs(threshold - 12.5) < 1e-9
    assert abs(tool.default_min_area_px(300) - threshold) < 1e-12
    assert len(truth["speck_area_px"]) == 2
    assert all(0 < a <= threshold / 2 for a in truth["speck_area_px"])
    assert "최소 면적 기본값보다 작음" in truth["description"] and "50 px" not in truth["description"]
    # 잡티는 분류에서 잡힌 뒤 잡티 제거로 빠집니다(잡티 픽셀 수 = 설계 넓이 합).
    res = analyze_image(rgb, auto=True, mm_per_px=mm_per_px_from_dpi((300, 300)), recipe="잎", settings={})
    assert res["counts"]["specks_removed"] == 2
    assert res["counts"]["speck_px"] == sum(truth["speck_area_px"])
    assert sum(o["area_px"] for o in res["objects"]) == truth["object_area_px"]
