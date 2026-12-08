"""tools/phase3_qa.py: 사진마다 QA 그림과 표를 만드는 도구.

작은 합성 폴더(한글 이름)로 끝까지 돌려 봅니다. 기대 개수는 장면을 만들 때 아는 정답입니다.
주의(analyze_image 의 경고)는 화면(표준 출력)과 QA 그림에만 보이고 CSV 에는 쓰지 않습니다(CLAUDE.md,
docs/DESIGN.md 6장 '주의'·11장). 합성 시범 잎(300 dpi)의 잡티는 최소 면적 기본값(DEFAULT_MIN_AREA_MM2)의
절반 이하라 물체로 남지 않아야 합니다(검증 지적 F2).
사진·폴더 이름에 cp949 밖 글자(이모지)가 있어도 cp949 표준 출력에서 멈추지 않고, 화면에만 '?' 로 적습니다
(검증 지적 V-03).
QA 그림의 주의 줄은 사진 아래 흰 여백에 씁니다(plantimg.qa 의 notice_area='below', DESIGN 1장 '상자보다 여백').
그래서 주의가 있는 사진의 QA 그림은 (H + 여백 높이, W, 3) 이고, 위쪽 H 행은 주의 없이 그린 그림과 픽셀까지 같습니다.
여백 높이의 기대값은 plantimg.qa.notice_height(같은 배치 규칙)에서 옵니다.
"""

import csv
import importlib.util
import io
import os

import numpy as np
import pytest

from plantimg import qa as qa_module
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
    # 설명 줄 → 권고 줄(pipeline 의 advice) → 이 도구에서 할 일(--dpi) 줄이 이어집니다.
    assert ("    주의 - 축척 없음: 축척이 없어 길이·면적을 px 단위로 냈습니다.\n"
            "      권고: mm 단위로 내려면 사진의 dpi를 입력하거나 자로 축척을 정해 주십시오.\n"
            "      이 도구에서는 --dpi 600처럼 스캔한 dpi를 주면 mm 단위로 냅니다.\n") in text
    assert "권고: dpi나 자로 축척을 정하면" not in text                      # 예전 권고 글
    header = [c.strip() for c in text.split("| 파일 |", 1)[1].split("\n", 1)[0].split("|")[:-1]]
    assert ["파일"] + header == tool.TABLE_COLUMNS == tool.COLUMNS + ["주의"]
    assert "| 낟알 1.png |" in text and text.count("| 축척 없음 |") == 1
    # QA 그림과 표
    # 주의('축척 없음')가 있으므로 사진 아래에 흰 여백이 붙습니다(높이는 plantimg.qa 의 배치 규칙).
    margin = qa_module.notice_height((240, 420), [NO_SCALE_BANNER])
    assert margin > 0
    qa = read_image(str(out / "낟알 1_QA.jpg"))
    assert qa.shape == (240 + margin, 420, 3)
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
    # 범례: 흰 실선(바깥에 검은 선) = 잰 물체, 흰·검 점선 + '!' = 주의 물체, '?' = 분리 의심, 가는 점선 +
    # '테두리'·'작음' = 뺀 물체, 물체 밖 가까이 놓인 번호 알약(지시선 없음), 사진 아래 흰 여백의 '주의' 줄과 범주
    # 이름, 접은 줄 '외 N건'.
    for line in tool.legend_lines():
        assert line in text
    legend = "\n".join(tool.legend_lines())
    for words in ("흰 실선(바깥에 검은 선)", "잰 물체", "흰·검 점선 + 번호 옆 '!'", "주의 물체", "번호 옆 '?'",
                  "분리 의심", "가는 점선", "'테두리'", "'작음'", "뺀 물체", "사진 아래 흰 여백", "'주의' 라벨",
                  "표본색 네모와 범주 이름", "'외 N건'", "번호 알약", "물체 밖 가까이",
                  "알약 높이의 %g배 안" % qa_module.PILL_MOVE_MAX, "물체와 잇는 선(지시선)은 없습니다",
                  "주의 줄이 %d개보다 많으면" % qa_module.NOTICE_BELOW_MAX_CAUTIONS):
        assert words in legend, words
    # 알약 자리 설명은 한 줄입니다.
    assert sum("번호 알약" in line for line in tool.legend_lines()) == 1
    # 예전 색 이름·영문 주의 줄·예전 접기 표시·예전 안내 자리('왼쪽 위 상자')·'양쪽에 검은 선'은 남아 있지 않습니다.
    for old in ("하늘색", "자홍", "주황", "노란", "노랑", "빨강", "회색 점선", "NO SCALE", "...(+N)", "(255, 255, 255)",
                "왼쪽 위", "양쪽에 검은 선", "낟알일 수도,"):
        assert old not in text, old
    assert "양쪽에 검은 선" not in tool.__doc__ and "왼쪽 위 상자" not in tool.__doc__
    assert "흰 실선(바깥에 검은 선)" in tool.__doc__ and "사진 아래 흰 여백" in tool.__doc__
    # 느낌표는 표시 기호 '!' 를 가리킬 때만 씁니다(DESIGN 7장).
    assert "!" not in text.replace("'!'", "")


# 검증 지적 V-03: 사진·폴더 이름에 cp949 밖 글자(이모지)가 있으면 cp949 표준 출력에서 UnicodeEncodeError 로
# 멈추고 표(CSV)가 만들어지지 않았습니다. 화면에는 그 글자를 '?' 로 적고, 실제 파일 경로·CSV 의 '파일' 칸·QA 그림
# 파일 이름은 원래 이름 그대로 둡니다. 계측값은 이름과 상관없이 같아야 합니다.
EMOJI_PHOTO = "낟알\U0001f33e.png"          # 낟알🌾.png
EMOJI_FOLDER = "입력 폴더\U0001f331"        # 입력 폴더🌱


def _check_emoji_outputs(out, rows_or_none=None):
    """결과 폴더의 QA 그림(원래 이름)과 CSV('파일' 칸 원래 이름, 계측 칸)를 확인합니다.

    dpi 가 없는 사진이라 '축척 없음' 주의 줄이 사진 아래 흰 여백에 붙습니다(높이는 plantimg.qa.notice_height)."""
    margin = qa_module.notice_height((240, 420), [NO_SCALE_BANNER])
    assert margin > 0
    qa = read_image(str(out / ("낟알\U0001f33e_QA.jpg")))
    assert qa.shape == (240 + margin, 420, 3)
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


# QA 그림의 안내 자리: 도구는 draw_qa 에 notice_area='below' 를 넘깁니다(사진 아래 흰 여백, DESIGN 1장
# '상자보다 여백'). 사진 부분(위쪽 H 행)은 주의 없이 그린 그림과 픽셀까지 같고(물체를 가리지 않음), 아래 여백에는
# '주의' 라벨 + 이유 한 줄이 있습니다. 주의가 없는 사진에는 여백을 붙이지 않습니다.

def _spy_draw(monkeypatch):
    calls = []
    real = tool.draw_qa

    def spy(*args, **kwargs):
        out = real(*args, **kwargs)
        plain = real(*args, **dict(kwargs, banner=None, info=None))     # 같은 그림, 주의 줄만 없음
        calls.append((kwargs, out, plain))
        return out

    monkeypatch.setattr(tool, "draw_qa", spy)
    return calls


def _dark(img, y0, y1, x0, x1):
    """여백의 [y0:y1, x0:x1] 에서 글자(--text, 짙은 회색)로 칠한 픽셀 수."""
    return int((img[y0:y1, x0:x1].max(axis=2) < 128).sum())


def test_qa_picture_writes_notice_below_photo(tmp_path, monkeypatch):
    calls = _spy_draw(monkeypatch)
    src = tmp_path / "입력"
    src.mkdir()
    write_image(str(src / "낟알 1.png"), grains_image())               # dpi 없음 → 주의 '축척 없음'
    out_dir = tmp_path / "결과"
    rows, failures = tool.run(str(src), str(out_dir), recipe="종자", split=True, stream=io.StringIO())
    assert failures == [] and len(calls) == 1
    kwargs, out, plain = calls[0]
    assert kwargs["notice_area"] == "below" == tool.QA_NOTICE_AREA
    assert kwargs["banner"] == [NO_SCALE_BANNER]
    h, w = 240, 420
    margin = qa_module.notice_height((h, w), [NO_SCALE_BANNER])
    assert margin > 0
    assert plain.shape == (h, w, 3) and out.shape == (h + margin, w, 3)
    # 위쪽 H 행 = 사진 위 표시(윤곽·번호), 주의 없이 그린 그림과 픽셀까지 같음(예전 왼쪽 위 상자가 없음)
    np.testing.assert_array_equal(out[:h], plain)
    # 아래 여백: 바탕 --bg, 맨 위 나눔선 --separator, '주의' 라벨(600) 자리와 이유(400) 자리에 글자
    below = out[h:]
    lay = qa_module._below_layout((h, w), [NO_SCALE_BANNER])
    assert lay["height"] == margin and [r["kind"] for r in lay["rows"]] == ["label"]
    assert np.all(below[:lay["rule"]] == qa_module.NOTICE_RULE_COLOR)
    assert (below.reshape(-1, 3) == qa_module.NOTICE_BG_COLOR).all(axis=1).mean() > 0.8
    row = lay["rows"][0]
    top, bottom = row["top"], row["top"] + lay["pitch"]
    assert _dark(below, top, bottom, row["label_x"], row["label_x"] + lay["label_w"]) > 10     # '주의'
    assert _dark(below, top, bottom, row["text_x"], w) > 50                                   # 이유 한 줄
    assert _dark(below, 0, top, 0, w) == 0 and _dark(below, bottom, margin, 0, w) == 0        # 그 밖은 빈 여백
    # 따로 그린 '주의' 라벨과 같은 자리·같은 글꼴인지: 라벨 칸을 Pillow 로 다시 그린 것과 같아야 합니다.
    from PIL import Image, ImageDraw, ImageFont
    font = ImageFont.truetype(os.path.join(ROOT, "plantimg", "fonts", qa_module.FONT_FILES[600]), lay["font_px"],
                              layout_engine=ImageFont.Layout.BASIC)
    canvas = Image.new("L", (w, margin), 0)
    ImageDraw.Draw(canvas).text((row["label_x"], row["pen_y"]), qa_module.NOTICE_LABEL, font=font, fill=255)
    ink = np.array(canvas)[top:bottom, :row["text_x"] - lay["gap"] // 2] > 0
    drawn = below[top:bottom, :row["text_x"] - lay["gap"] // 2].max(axis=2) < 255
    np.testing.assert_array_equal(drawn, ink)
    # 저장한 JPG 도 같은 모양(JPEG 라 값은 근사): 위쪽은 사진 표시, 아래는 흰 여백에 짙은 글자
    saved = read_image(str(out_dir / "낟알 1_QA.jpg"))
    assert saved.shape == out.shape
    assert np.abs(saved[:h].astype(int) - plain.astype(int)).mean() < 3
    assert np.median(saved[h + lay["rule"] + 1:]) >= 250 and (saved[h:].max(axis=2) < 100).sum() > 50


def test_qa_picture_without_notice_has_no_margin(tmp_path, monkeypatch):
    """주의가 없는 사진(dpi 가 적힌 사진)은 여백 없이 원본 크기 그대로입니다."""
    calls = _spy_draw(monkeypatch)
    src = tmp_path / "입력"
    src.mkdir()
    write_image(str(src / "600dpi.png"), grains_image())
    tool._add_png_dpi(str(src / "600dpi.png"), 600)
    out_dir = tmp_path / "결과"
    rows, failures = tool.run(str(src), str(out_dir), recipe="종자", split=True, stream=io.StringIO())
    assert failures == [] and rows[0]["주의"] == ""
    kwargs, out, plain = calls[0]
    assert kwargs["notice_area"] == "below" and kwargs["banner"] is None
    assert out.shape == plain.shape == (240, 420, 3)
    np.testing.assert_array_equal(out, plain)
    assert read_image(str(out_dir / "600dpi_QA.jpg")).shape == (240, 420, 3)


def test_process_one_reports_notice_layout(tmp_path):
    """process_one 의 extra 에 여백 높이와 쓴 안내 줄을 남깁니다(draw_qa(info=...) 그대로)."""
    src = tmp_path / "입력"
    src.mkdir()
    write_image(str(src / "낟알 1.png"), grains_image())
    out_dir = tmp_path / "결과"
    out_dir.mkdir()
    _, extra = tool.process_one(str(src / "낟알 1.png"), str(out_dir), "종자", {"split": True})
    margin = qa_module.notice_height((240, 420), [NO_SCALE_BANNER])
    assert extra["notice_height"] == margin and extra["notice_drawn"] is True
    assert extra["notice_rows"] == [("label", NO_SCALE_BANNER)]
    assert extra["qa_shape"] == (240 + margin, 420, 3) and extra["pills_unplaced"] == []


def test_tiny_photo_notes_when_notice_cannot_be_drawn(tmp_path):
    """너비가 글자 하나보다 좁아 여백에도 주의를 쓸 수 없으면(draw_qa info['notice_drawn'] False) 화면에 알립니다."""
    src = tmp_path / "입력"
    src.mkdir()
    rgb = np.full((60, 8, 3), 10, dtype=np.uint8)
    rgb[20:40, 2:6] = (196, 160, 104)
    write_image(str(src / "좁은 사진.png"), rgb)
    assert not qa_module.notice_plan((60, 8), [NO_SCALE_BANNER])["drawn"]
    stream = io.StringIO()
    rows, failures = tool.run(str(src), str(tmp_path / "결과"), stream=stream)
    assert failures == []
    text = stream.getvalue()
    assert tool.NOTICE_NOT_DRAWN_NOTE in text
    assert "주의 - 축척 없음" in text                                     # 내용은 화면의 설명 줄에 있습니다
    assert read_image(str(tmp_path / "결과" / "좁은 사진_QA.jpg")).shape == (60, 8, 3)


def test_unplaced_pills_are_reported_on_screen(tmp_path, monkeypatch):
    """draw_qa 가 빈자리가 없어 알약을 빼면(info['pills_unplaced'], 보통 빈 목록) 화면에 그 수를 적습니다."""
    real = tool.draw_qa

    def crowded(*args, **kwargs):
        out = real(*args, **kwargs)
        kwargs["info"]["pills_unplaced"] = ["3", "4!"]
        return out

    monkeypatch.setattr(tool, "draw_qa", crowded)
    src = tmp_path / "입력"
    src.mkdir()
    write_image(str(src / "낟알 1.png"), grains_image())
    stream = io.StringIO()
    rows, failures = tool.run(str(src), str(tmp_path / "결과"), stream=stream)
    assert failures == []
    text = stream.getvalue()
    assert "    QA 그림에 빈자리가 없어 번호 알약 2개를 쓰지 못했습니다. 결과표의 번호는 그대로입니다." in text
    # 보통(빼는 알약 없음)은 이 줄이 없습니다.
    monkeypatch.setattr(tool, "draw_qa", real)
    stream = io.StringIO()
    tool.run(str(src), str(tmp_path / "결과2"), stream=stream)
    assert "빈자리가 없어" not in stream.getvalue()


# ---------------------------------------------------------------------------
# 검증 지적 TOOL-R3-1: 빈자리가 없어 빠진 알약을 번호 알약과 뺀 물체의 이유 알약('테두리'·'작음')으로 나눠 적습니다.
# 예전에는 info['pills_unplaced'] 의 길이를 모두 '번호 알약' 수로 적어, 뺀 물체의 '테두리' 알약 하나만 빠져도
# 'QA 그림에 빈자리가 없어 번호 알약 1개를 쓰지 못했습니다.' 라고 적었습니다(빠진 번호가 없는데도).
# ---------------------------------------------------------------------------

def _crowded_result(reason="small"):
    """26 px 네모 16개가 3 px 틈으로 빽빽이 놓인 4 × 4 격자와, 가운데 틈의 3 × 3 px 뺀 물체 하나.

    돌려주는 값: (rgb, analyze_image 꼴의 결과 dict). 결과는 장면을 만들 때 아는 정답으로 채웁니다(물체 16개, 뺀 물체
    1개, 경고 없음). 번호 알약은 모두 물체 안 첫 자리에 들어가지만, 뺀 물체의 이유 알약은 첫 자리가 이웃 번호
    알약에 막히고 둘레(알약 높이의 PILL_MOVE_MAX 배 안)에도 빈자리가 없어 실제 draw_qa 가 그 알약만 뺍니다.
    """
    side, gap, n, margin, speck = 26, 3, 4, 16, 3
    size = 2 * margin + n * side + (n - 1) * gap
    labels = np.zeros((size, size), dtype=np.int32)
    k = 0
    for j in range(n):
        for i in range(n):
            k += 1
            y, x = margin + j * (side + gap), margin + i * (side + gap)
            labels[y:y + side, x:x + side] = k
    rgb = np.full((size, size, 3), 10, dtype=np.uint8)
    rgb[labels > 0] = (196, 160, 104)
    s = margin + (n // 2) * (side + gap) - gap             # 가운데 네 칸 사이 틈
    rgb[s:s + speck, s:s + speck] = (196, 160, 104)
    objects = [{"label": k, "flags": [], "area_px": side * side} for k in range(1, n * n + 1)]
    excluded = [{"reason": reason, "area_px": speck * speck, "bbox": [s, s, speck, speck]}]
    res = {"labels": labels, "objects": objects, "excluded": excluded, "auto_info": None, "unit": "px",
           "warnings": []}
    return rgb, res


def test_unplaced_pill_lines_split_numbers_and_reason_tags():
    """빠진 알약 글 목록을 번호 알약과 뺀 물체의 이유 알약으로 나눠 셉니다. 빠진 종류만 한 줄씩 적습니다."""
    col = tool.EXCLUDED_COLUMN
    assert col == "뺀 물체 수(테두리·작음)" and col in tool.COLUMNS
    # 검증 지적의 장면: 뺀 물체의 '테두리' 알약 하나만 빠짐 → '번호 알약' 이라고 적지 않습니다.
    lines = tool.unplaced_pill_lines(["테두리"])
    assert lines == ["    QA 그림에 빈자리가 없어 뺀 물체의 이유 알약 '테두리' 1개를 쓰지 못했습니다. "
                     "이유별 수는 표의 '뺀 물체 수(테두리·작음)' 칸에 있습니다."]
    assert not any("번호 알약" in line for line in lines)
    # 번호만(예전과 같은 글)
    assert tool.unplaced_pill_lines(["3", "4!"]) == [
        "    QA 그림에 빈자리가 없어 번호 알약 2개를 쓰지 못했습니다. 결과표의 번호는 그대로입니다."]
    # 섞임: 번호(분리 의심 '?'·주의 '!' 포함) 3개, '테두리' 2개, '작음' 1개. 이유는 EXCLUDED_TAGS 순서
    mixed = ["12?", "작음", "3", "테두리", "4!", "테두리"]
    assert tool.unplaced_pill_counts(mixed) == {"numbers": 3, "tags": [("테두리", 2), ("작음", 1)], "others": []}
    assert tool.unplaced_pill_lines(mixed) == [
        tool.PILLS_UNPLACED_NUMBER_NOTE % 3,
        tool.PILLS_UNPLACED_TAG_NOTE % ("'테두리' 2개, '작음' 1개", col),
    ]
    # 번호 없이 그린 표시만 빠진 경우(이 도구에서는 생기지 않지만 '번호 알약' 으로 세지 않습니다)
    assert tool.unplaced_pill_lines(["!", "?", "!"]) == [tool.PILLS_UNPLACED_OTHER_NOTE % "'!' 2개, '?' 1개"]
    assert tool.unplaced_pill_lines([]) == [] and tool.unplaced_pill_lines(None) == []
    # 화면 글은 cp949 로 인코딩됩니다(한국어 Windows 콘솔)
    for line in tool.unplaced_pill_lines(mixed + ["!"]):
        line.encode("cp949")
        assert "!" not in line.replace("'!'", "")                  # 느낌표는 표시 글자로만(DESIGN 7장)


def test_unplaced_reason_pill_reported_as_reason_on_screen(tmp_path, monkeypatch):
    """draw_qa 가 뺀 물체의 이유 알약만 빼면(info['pills_unplaced'] == ['테두리']) 화면에 '번호 알약' 이라고 적지
    않고 '테두리' 알약이라고 적습니다(검증 지적 TOOL-R3-1. 고치기 전에는 '번호 알약 1개'였습니다)."""
    real = tool.draw_qa

    def crowded(*args, **kwargs):
        out = real(*args, **kwargs)
        kwargs["info"]["pills_unplaced"] = ["테두리"]
        return out

    monkeypatch.setattr(tool, "draw_qa", crowded)
    src = tmp_path / "입력"
    src.mkdir()
    write_image(str(src / "낟알 1.png"), grains_image())
    stream = io.StringIO()
    rows, failures = tool.run(str(src), str(tmp_path / "결과"), stream=stream)
    assert failures == []
    text = stream.getvalue()
    assert "빈자리가 없어 번호 알약" not in text
    assert ("    QA 그림에 빈자리가 없어 뺀 물체의 이유 알약 '테두리' 1개를 쓰지 못했습니다. 이유별 수는 표의 "
            "'뺀 물체 수(테두리·작음)' 칸에 있습니다.") in text.splitlines()


def test_real_crowded_picture_drops_only_reason_pill_and_tool_says_so(tmp_path, monkeypatch):
    """실제 draw_qa 가 빽빽한 장면에서 뺀 물체의 이유 알약('작음')만 빼는 경우를 도구로 끝까지 돌립니다.

    analyze_image 만 장면의 정답 결과로 바꿔 끼웁니다(QA 그림은 진짜 draw_qa 가 그립니다). 번호 알약은 16개 모두
    그렸으므로 화면에 '번호 알약' 줄이 없어야 하고, '작음' 알약 1개를 쓰지 못했다는 줄이 있어야 합니다.
    """
    rgb, res = _crowded_result("small")
    # 전제: 이 장면에서 실제 draw_qa 는 번호 알약 16개를 모두 그리고 '작음' 알약 하나만 뺍니다.
    info = {}
    qa_module.draw_qa(rgb, res["labels"], flags=res["objects"], excluded=res["excluded"], banner=None,
                      notice_area="below", info=info)
    assert info["pills_unplaced"] == ["작음"], "장면의 전제가 바뀌었습니다(빠진 알약: %r)" % (info["pills_unplaced"],)
    assert sum(1 for _, _, kind in info["pills"] if kind == "number") == 16

    calls = []

    def fake_analyze(*args, **kwargs):
        calls.append(kwargs)
        return res

    monkeypatch.setattr(tool, "analyze_image", fake_analyze)
    src = tmp_path / "입력"
    src.mkdir()
    write_image(str(src / "빽빽한 낟알.png"), rgb)
    stream = io.StringIO()
    rows, failures = tool.run(str(src), str(tmp_path / "결과"), stream=stream)
    assert failures == [] and len(calls) == 1
    text = stream.getvalue()
    assert "빈자리가 없어 번호 알약" not in text                          # 빠진 번호 알약은 없습니다
    assert tool.PILLS_UNPLACED_TAG_NOTE % ("'작음' 1개", tool.EXCLUDED_COLUMN) in text.splitlines()
    assert rows[0]["물체 수"] == 16 and rows[0][tool.EXCLUDED_COLUMN] == "1(테두리 0, 작음 1)"
    # process_one 의 extra 는 draw_qa 의 info 그대로입니다(글 목록).
    _, extra = tool.process_one(str(src / "빽빽한 낟알.png"), str(tmp_path / "결과"), "종자", {"split": True})
    assert extra["pills_unplaced"] == ["작음"]
    assert tool.unplaced_pill_lines(extra["pills_unplaced"]) == [
        tool.PILLS_UNPLACED_TAG_NOTE % ("'작음' 1개", tool.EXCLUDED_COLUMN)]
