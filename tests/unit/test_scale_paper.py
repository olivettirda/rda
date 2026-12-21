"""용지(A4) 축척(Phase 9 갈래 S)의 시험: 처음 축척 순서, PUT 검사, 주의 글, 같은 폴더에 적용, 파일이 바뀐 사진의 축척
다시 정하기(rebase), 되돌리기, 분석 조건 기록(json·xlsx 시트 3).

설계(BRIEF 갈래 S)
- mm/px = 용지 짧은 변 mm ÷ 사진 짧은 변 px(정사각 픽셀 가정). 기본 용지는 A4(210 × 297 mm).
- 처음 축척: (가) 사진의 긴 변/짧은 변 비가 A4(297/210)와 |비_사진/비_용지 − 1| ≤ 1 % 이면 A4 가정 → (나) 파일 dpi →
  (다) 축척 없음. 사진 크기는 파일 머리에서 읽습니다(plantimg.io.read_image_size). 읽지 못하면 (나)·(다).
- 용지 축척에 쓸 수 있는 파일 dpi 가 있고 두 mm/px 가 1 % 넘게 다르면 '주의'(두 값 + [파일 값 쓰기]). 1 % 안이면 출처 글에
  '파일 dpi와 맞음'. 사용자가 넣은 용지의 비가 사진과 1 % 넘게 다르면 '주의'. 출처 글에는 늘 '가정'.

기대값의 출처: mm/px 는 위 식을 이 시험 안에서 계산합니다(210/420 = 0.5 등). 경계 크기(짧은 변 10000 px 의 긴 변
14283·14286·14001·14002 px)는 비의 차이를 이 시험 안에서 계산해 1 % 의 안팎임을 함께 확인합니다.
사진은 모두 이 시험이 만드는 합성 사진(검은 바탕 또는 tools/phase7_scenes 의 낟알 사진)입니다. 실제 사진이 아닙니다.
"""

import copy
import json
import math
import os
import re
import sys

import numpy as np
import pytest

from plantimg.api import write_image
from plantimg.app import session as SS
from plantimg.app.session import (
    PAPER_A4_MM,
    PAPER_DPI_ADVICE,
    PAPER_DPI_DEFAULT_ADVICE,
    PAPER_MM_MAX,
    PAPER_MM_MIN,
    PAPER_RANGE_TEXT,
    PAPER_RATIO_ADVICE,
    TEXT,
    Session,
    SessionError,
    build_scale,
    initial_scale,
    paper_warnings,
    scale_warnings,
)

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from test_app_api import Api, assert_error, make_app  # noqa: E402

A4_RATIO = 297.0 / 210.0
A4_SOURCE = "A4 용지 가정(210 × 297 mm)"


def fi(size=None, dpi=None, source="PNG pHYs 청크", exif=None):
    """file_info(Session._read_resolution 과 같은 꼴). size 는 [가로, 세로] px 또는 None(읽지 못함)."""
    res = {"dpi": (float(dpi), float(dpi)) if isinstance(dpi, (int, float)) else dpi, "format": "PNG",
           "source": source if dpi is not None else "", "raw": None, "raw_unit": None, "note": None,
           "exif_dpi": exif}
    return SS._file_info(res, size)


def gap(w, h, paper=PAPER_A4_MM):
    """|비_사진 / 비_용지 − 1|(비는 긴 변/짧은 변). 시험 안에서 따로 셉니다."""
    photo = max(w, h) / min(w, h)
    pap = max(paper) / min(paper)
    return abs(photo / pap - 1.0)


def codes(warns):
    return [w["code"] for w in warns]


def check_text_rules(w):
    """주의 글 규칙(DESIGN 7장): 느낌표 없음, cp949 로 쓸 수 있음. 짧은 글(banner)이 없고 글과 할 일이 합쳐 두 문장
    이하라서 화면(app.js warningNode)이 접지 않고 모두 보입니다(두 값과 [파일 값 쓰기] 안내가 바로 보이게)."""
    for key in ("message", "advice"):
        text = w[key]
        assert isinstance(text, str) and text.strip(), (key, w)
        assert "!" not in text, text
        text.encode("cp949")
    assert w["banner"] == ""
    # 문장 수: 존댓말 문장 끝('…다.', '…오.')을 셉니다(수의 소수점은 세지 않음)
    assert len(re.findall(r"[다오]\.", w["message"] + " " + w["advice"])) == 2, w
    assert w["level"] == "warning" and w["kind"] == "주의"


# ---------------------------------------------------------------------------
# 처음 축척 순서(설계 2)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("size", [[420, 594], [594, 420], [1654, 2339], [2339, 1654], [2480, 3508]])
def test_A4_비인_사진은_A4_용지_가정이_처음_축척(size):
    s = initial_scale(fi(size))
    assert s["method"] == "paper" and s["from"] == "auto"
    assert s["source"] == A4_SOURCE
    assert s["mm_per_px"] == pytest.approx(210.0 / min(size), rel=0, abs=1e-15)
    assert s["dpi"] == pytest.approx(25.4 / s["mm_per_px"])
    assert s["paper_mm"] == [210.0, 297.0] and s["size_px"] == list(size) and s["unit"] == "mm"
    assert scale_warnings(s) == []                      # dpi 가 없고 비가 맞으면 주의가 없습니다


@pytest.mark.parametrize("long_side, inside", [(14283, True), (14286, False), (14002, True), (14001, False)])
@pytest.mark.parametrize("portrait", [True, False])
def test_비_1퍼센트_경계(long_side, inside, portrait):
    g = gap(10000, long_side)
    # 이 크기들이 1 % 의 바로 안(0.99 %대)·바로 밖(1.00~1.02 %)인지 먼저 확인합니다
    if inside:
        assert 0.0099 <= g < 0.0100, g
    else:
        assert 0.0100 < g < 0.0102, g
    size = [10000, long_side] if portrait else [long_side, 10000]
    s = initial_scale(fi(size, dpi=300))
    if inside:
        assert s["method"] == "paper" and s["from"] == "auto", (size, g)
        assert s["mm_per_px"] == pytest.approx(210.0 / 10000)
    else:
        assert s["method"] == "dpi" and s["from"] == "file", (size, g)
        assert s["mm_per_px"] == pytest.approx(25.4 / 300)


@pytest.mark.parametrize("size", [[4000, 3000], [3000, 4000], [6000, 4000], [4000, 6000], [1600, 1100], [320, 240],
                                  [1000, 1000]])
def test_카메라_4대3_3대2_사진에는_A4를_쓰지_않음(size):
    assert gap(*size) > 0.01
    assert initial_scale(fi(size, dpi=72))["method"] == "dpi"
    s = initial_scale(fi(size))
    assert s["method"] == "none" and s["mm_per_px"] is None


def test_크기를_못_읽으면_파일_dpi_그다음_축척_없음():
    s = initial_scale(fi(None, dpi=600))
    assert s["method"] == "dpi" and s["mm_per_px"] == pytest.approx(25.4 / 600)
    assert s["paper_mm"] is None and s["size_px"] is None
    s = initial_scale(fi(None))
    assert s["method"] == "none" and s["source"] == "없음"
    assert initial_scale(None)["method"] == "none"
    # 크기 값이 깨져 있어도(0, 음수, 글자) 용지로 가지 않습니다
    for bad in ([0, 594], [-420, 594], ["a", 594], [420], None):
        info = fi([420, 594])
        info["size_px"] = bad
        assert initial_scale(info)["method"] == "none", bad


def test_auto_paper_끄면_파일_dpi():
    s = initial_scale(fi([420, 594], dpi=600), auto_paper=False)
    assert s["method"] == "dpi" and s["from"] == "file"
    assert initial_scale(fi([420, 594]), auto_paper=False)["method"] == "none"


def test_A4_mm_px_가_범위_밖이면_용지를_쓰지_않음():
    # 짧은 변 1000000 px 이면 210/1e6 = 0.00021 mm/px < MM_PER_PX_MIN(0.000254)
    size = [1000000, 1414286]
    assert gap(*size) <= 0.01 and 210.0 / size[0] < SS.MM_PER_PX_MIN
    assert initial_scale(fi(size, dpi=300))["method"] == "dpi"
    assert initial_scale(fi(size))["method"] == "none"


# ---------------------------------------------------------------------------
# 파일 dpi 와 견줌(설계 3)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("dpi, match", [(256.4, True), (256.6, False), (251.5, True), (251.4, False), (254, True)])
def test_파일_dpi_1퍼센트_안이면_맞음_밖이면_주의(dpi, match):
    size = [2100, 2970]                              # 210/2100 = 0.1 mm/px, 파일 dpi 의 mm/px = 25.4/dpi
    diff = 0.1 / (25.4 / dpi) - 1.0
    assert (abs(diff) <= 0.01) == match, diff
    s = initial_scale(fi(size, dpi=dpi))
    assert s["method"] == "paper" and s["mm_per_px"] == pytest.approx(0.1)
    warns = scale_warnings(s)
    if match:
        assert s["source"] == A4_SOURCE + " · 파일 dpi와 맞음"
        assert warns == []
    else:
        assert s["source"] == A4_SOURCE
        assert codes(warns) == ["paper_dpi"]
        w = warns[0]
        check_text_rules(w)
        assert w["message"] == "용지 가정 축척은 0.1000 mm/px이고 파일의 dpi(%s)로는 %s mm/px입니다." % (
            ("%.4f" % dpi).rstrip("0").rstrip("."), "%#.4g" % (25.4 / dpi))
        assert w["advice"] == PAPER_DPI_ADVICE and "[파일 값 쓰기]" in w["advice"]
        assert w["details"]["file_dpi"] == pytest.approx(dpi)
        assert w["details"]["difference"] == pytest.approx(diff)


@pytest.mark.parametrize("dpi", [72, 96])
def test_파일_dpi_가_72_96_이면_기본값_안내(dpi):
    s = initial_scale(fi([2100, 2970], dpi=dpi))
    warns = scale_warnings(s)
    assert codes(warns) == ["paper_dpi"] and warns[0]["advice"] == PAPER_DPI_DEFAULT_ADVICE
    check_text_rules(warns[0])


def test_쓸_수_없는_파일_dpi_는_견주지_않음():
    # 가로·세로가 다른 dpi, 범위 밖 dpi 는 용지 mm/px 와 견주지 않습니다(주의도 없음)
    for dpi in ([300.0, 150.0], 0.5, 200000):
        s = initial_scale(fi([2100, 2970], dpi=dpi))
        assert s["method"] == "paper" and s["source"] == A4_SOURCE, dpi
        assert scale_warnings(s) == [], dpi


# ---------------------------------------------------------------------------
# PUT 본문 검사(build_scale)
# ---------------------------------------------------------------------------

def test_사용자_용지_적용():
    info = fi([1654, 2339], dpi=200)
    s = build_scale({"method": "paper", "paper_mm": [182, 257]}, info)
    assert s["method"] == "paper" and s["from"] == "input"
    assert s["source"] == "용지 가정(182 × 257 mm)"
    assert s["mm_per_px"] == pytest.approx(182.0 / 1654)
    assert s["paper_mm"] == [182.0, 257.0] and s["size_px"] == [1654, 2339]
    # 가로·세로를 바꿔 넣어도 짧은 변끼리 맞춥니다
    t = build_scale({"method": "paper", "paper_mm": [257, 182]}, info)
    assert t["mm_per_px"] == s["mm_per_px"] and t["source"] == "용지 가정(257 × 182 mm)"
    a4 = build_scale({"method": "paper", "paper_mm": [297, 210]}, info)
    assert a4["source"].startswith("A4 용지 가정(297 × 210 mm)")
    assert a4["mm_per_px"] == pytest.approx(210.0 / 1654)
    # 소수 용지
    d = build_scale({"method": "paper", "paper_mm": [215.9, 279.4]}, fi([2159, 2794]))
    assert d["source"] == "용지 가정(215.9 × 279.4 mm)" and d["mm_per_px"] == pytest.approx(0.1)


@pytest.mark.parametrize("paper", [None, [], [210], [210, 297, 1], "210x297", ["210", 297], [True, 297],
                                   [float("nan"), 297], [float("inf"), 297], [210, -297], [0, 297],
                                   [PAPER_MM_MIN - 0.01, 297], [210, PAPER_MM_MAX + 0.01], [1e300, 297],
                                   {"w": 210, "h": 297}])
def test_용지_값이_틀리면_bad_scale(paper):
    with pytest.raises(SessionError) as e:
        build_scale({"method": "paper", "paper_mm": paper}, fi([420, 594]))
    assert e.value.code == "bad_scale"
    assert (e.value.message, e.value.advice) == PAPER_RANGE_TEXT["paper"]
    assert "10~2000 mm" in e.value.advice and "!" not in e.value.message + e.value.advice


def test_용지_한_변_경계_10_2000_은_받음():
    s = build_scale({"method": "paper", "paper_mm": [PAPER_MM_MIN, PAPER_MM_MAX]}, fi([1000, 2000]))
    assert s["mm_per_px"] == pytest.approx(10.0 / 1000)


def test_mm_px_가_범위_밖이면_bad_scale():
    # 사진 짧은 변 10 px 에 2000 mm 용지 → 200 mm/px > MM_PER_PX_MAX(25.4)
    with pytest.raises(SessionError) as e:
        build_scale({"method": "paper", "paper_mm": [2000, 2000]}, fi([10, 10]))
    assert e.value.code == "bad_scale"
    assert (e.value.message, e.value.advice) == PAPER_RANGE_TEXT["paper_px"]


def test_사진_크기를_모르면_paper_no_size():
    with pytest.raises(SessionError) as e:
        build_scale({"method": "paper", "paper_mm": [210, 297]}, fi(None, dpi=300))
    assert e.value.code == "paper_no_size" and (e.value.message, e.value.advice) == TEXT["paper_no_size"]
    with pytest.raises(SessionError):
        build_scale({"method": "paper", "paper_mm": [210, 297]}, None)


def test_읽은_사진_크기가_파일_머리보다_앞섬():
    s = build_scale({"method": "paper", "paper_mm": [210, 297]}, fi([420, 594]), size_px=[840, 1188])
    assert s["mm_per_px"] == pytest.approx(0.25) and s["size_px"] == [840, 1188]
    s = build_scale({"method": "paper", "paper_mm": [210, 297]}, fi(None), size_px=[840, 1188])
    assert s["mm_per_px"] == pytest.approx(0.25)


# ---------------------------------------------------------------------------
# 비가 다른 용지의 주의(설계 3)
# ---------------------------------------------------------------------------

def test_사용자_용지의_비가_다르면_주의():
    s = build_scale({"method": "paper", "paper_mm": [216, 279]}, fi([1654, 2339]))
    warns = scale_warnings(s)
    assert codes(warns) == ["paper_ratio"]
    w = warns[0]
    check_text_rules(w)
    assert w["message"] == ("사진의 긴 변/짧은 변 비(%.3f)가 용지(216 × 279 mm)의 비(%.3f)와 1 %% 넘게 다릅니다."
                            % (2339 / 1654, 279 / 216))
    assert w["advice"] == PAPER_RATIO_ADVICE
    assert w["details"]["size_px"] == [1654, 2339] and w["details"]["paper_mm"] == [216.0, 279.0]
    # 비가 1 % 안이면 주의가 없습니다(A4 를 가로로 넣어도 같은 비)
    assert scale_warnings(build_scale({"method": "paper", "paper_mm": [297, 210]}, fi([1654, 2339]))) == []


def test_비와_dpi_둘_다_다르면_주의_둘():
    s = build_scale({"method": "paper", "paper_mm": [216, 279]}, fi([1654, 2339], dpi=600))
    assert codes(scale_warnings(s)) == ["paper_dpi", "paper_ratio"]
    assert codes(paper_warnings(s)) == ["paper_dpi", "paper_ratio"]
    assert paper_warnings(initial_scale(fi([1654, 2339], dpi=600), auto_paper=False)) == []


# ---------------------------------------------------------------------------
# 파일이 바뀐 사진의 축척 다시 정하기(_rebase_scale)
# ---------------------------------------------------------------------------

def test_rebase_자동_A4_는_새_파일로_다시_정함():
    old, new = fi([420, 594]), fi([800, 600], dpi=300)
    s = SS._rebase_scale(initial_scale(old), old, new)
    assert s["method"] == "dpi" and s["mm_per_px"] == pytest.approx(25.4 / 300)
    other = fi([840, 1188])
    s = SS._rebase_scale(initial_scale(old), old, other)
    assert s["method"] == "paper" and s["from"] == "auto" and s["mm_per_px"] == pytest.approx(0.25)


def test_rebase_사용자_용지는_크기를_두고_새_사진_크기로_다시_셈():
    old, new = fi([1654, 2339], dpi=200), fi([827, 1170])
    s0 = build_scale({"method": "paper", "paper_mm": [182, 257]}, old)
    s = SS._rebase_scale(s0, old, new)
    assert s["method"] == "paper" and s["from"] == "input" and s["paper_mm"] == [182.0, 257.0]
    assert s["size_px"] == [827, 1170] and s["mm_per_px"] == pytest.approx(182.0 / 827)
    assert s["file"] == new and s["source"] == "용지 가정(182 × 257 mm)"
    assert s0["size_px"] == [1654, 2339]                 # 받은 dict 는 고치지 않습니다
    # 같은 폴더에서 가져온 용지는 가져온 사진 이름을 둡니다
    f0 = SS._paper_scale(old, [182, 257], "folder", applied_from="첫째.png")
    f = SS._rebase_scale(f0, old, new)
    assert f["from"] == "folder" and f["applied_from"] == "첫째.png"
    assert f["source"] == "용지 가정(182 × 257 mm) · '첫째.png'에서 가져옴"
    assert f["mm_per_px"] == pytest.approx(182.0 / 827)
    # 새 크기를 모르면 처음 축척(옛 크기의 mm/px 를 쓰지 않음)
    gone = SS._rebase_scale(s0, old, fi(None, dpi=300))
    assert gone["method"] == "dpi" and gone["mm_per_px"] == pytest.approx(25.4 / 300)


def test_same_scale_은_용지_크기를_봄():
    info = fi([2100, 2970])
    a = build_scale({"method": "paper", "paper_mm": [210, 297]}, info)
    b = build_scale({"method": "paper", "paper_mm": [210, 400]}, info)
    assert a["mm_per_px"] == b["mm_per_px"]
    assert not SS._same_scale(a, b)
    assert SS._same_scale(a, copy.deepcopy(a))
    assert SS._same_scale(a, dict(a, source="다른 글"))


def test_분석_조건_기록에_주의를_붙임():
    s = build_scale({"method": "paper", "paper_mm": [216, 279]}, fi([1654, 2339], dpi=600))
    rec = SS._scale_record(s)
    assert [w["code"] for w in rec["warnings"]] == ["paper_dpi", "paper_ratio"]
    assert set(rec["warnings"][0]) == {"code", "message"}
    assert "warnings" not in s                          # 받은 dict 는 고치지 않습니다
    plain = initial_scale(fi([800, 600], dpi=300))
    assert SS._scale_record(plain) == plain             # 다른 축척의 기록은 예전과 같습니다
    assert "warnings" not in SS._scale_record(plain)


# ---------------------------------------------------------------------------
# 화면 서버(Flask 시험 손님): 열기, PUT, 되돌리기, 같은 폴더에 적용, 파일이 바뀐 사진, 내보내기
# ---------------------------------------------------------------------------

def _scenes():
    import batch_scenes as S
    return S._tool("phase7_scenes")


def photo(folder, name, size_hw, dpi=None, index=1):
    """합성 낟알 사진(tools/phase7_scenes.grain_photo). size_hw 는 (세로, 가로) px, dpi 를 주면 PNG pHYs 로 적습니다."""
    tool = _scenes()
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, name)
    write_image(path, tool.grain_photo(index, size=size_hw))
    if dpi is not None:
        tool.add_png_dpi(path, dpi)
    return path


@pytest.fixture
def api(tmp_path):
    client = Api(make_app(tmp_path))
    yield client
    client.session.close()


def put_scale(api, image_id, body):
    body = dict(body, base_version=api.version(image_id))
    return api.put("/api/images/%s/scale" % image_id, body)


def test_화면_A4_비_사진을_열면_A4_용지_가정(api, tmp_path):
    folder = os.path.join(str(tmp_path), "사진")
    a = photo(folder, "A4 세로.png", (594, 420), dpi=50.8)          # 210/420 = 0.5 mm/px = 50.8 dpi
    b = photo(folder, "A4 가로 600dpi.png", (420, 594), dpi=600, index=2)
    c = photo(folder, "카메라 4대3.png", (300, 400), dpi=600, index=3)
    ia, ib, ic = api.open(a, b, c)
    sa = api.info(ia)["scale"]
    assert (sa["method"], sa["from"], sa["source"]) == ("paper", "auto", A4_SOURCE + " · 파일 dpi와 맞음")
    assert sa["mm_per_px"] == pytest.approx(0.5) and sa["paper_mm"] == [210.0, 297.0] and sa["size_px"] == [420, 594]
    assert api.info(ia)["scale_warnings"] == []
    info_b = api.info(ib)
    assert info_b["scale"]["source"] == A4_SOURCE and info_b["scale"]["mm_per_px"] == pytest.approx(0.5)
    assert codes(info_b["scale_warnings"]) == ["paper_dpi"]
    assert "paper_dpi" in codes(info_b["warnings"])
    sc = api.info(ic)["scale"]
    assert sc["method"] == "dpi" and sc["from"] == "file"


def test_화면_PUT_용지와_파일_값_쓰기와_되돌리기(api, tmp_path):
    a = photo(os.path.join(str(tmp_path), "사진"), "A4.png", (594, 420), dpi=600)
    (ia,) = api.open(a)
    r = put_scale(api, ia, {"method": "paper", "paper_mm": [182, 257]})
    assert r.status_code == 200, r.get_json()
    body = r.get_json()
    assert body["scale"]["source"] == "용지 가정(182 × 257 mm)" and body["scale"]["from"] == "input"
    assert body["scale"]["mm_per_px"] == pytest.approx(182.0 / 420)
    assert codes(body["warnings"]) == ["paper_dpi"]
    assert body["job_id"] is None and body["history"]["can_undo"] is True
    # 틀린 값은 400 bad_scale 이고 축척은 그대로입니다
    v = api.version(ia)
    assert_error(put_scale(api, ia, {"method": "paper", "paper_mm": [5, 297]}), 400, "bad_scale")
    assert_error(put_scale(api, ia, {"method": "paper", "paper_mm": "A4"}), 400, "bad_scale")
    assert api.version(ia) == v and api.info(ia)["scale"]["paper_mm"] == [182.0, 257.0]
    # [파일 값 쓰기] = dpi null
    r = put_scale(api, ia, {"method": "dpi", "dpi": None})
    assert r.status_code == 200 and r.get_json()["scale"]["from"] == "file"
    assert r.get_json()["scale"]["mm_per_px"] == pytest.approx(1000.0 / round(600 / 0.0254))
    # 되돌리기: 사용자 용지 → 자동 A4
    assert api.undo(ia).status_code == 200
    assert api.info(ia)["scale"]["source"] == "용지 가정(182 × 257 mm)"
    assert api.undo(ia).status_code == 200
    s = api.info(ia)["scale"]
    assert (s["from"], s["source"]) == ("auto", A4_SOURCE)
    assert api.undo(ia, "redo").status_code == 200
    assert api.info(ia)["scale"]["paper_mm"] == [182.0, 257.0]


def test_화면_분석한_사진에_용지를_넣으면_다시_분석(api, tmp_path):
    a = photo(os.path.join(str(tmp_path), "사진"), "A4.png", (594, 420), dpi=50.8)
    (ia,) = api.open(a)
    api.load(ia)
    api.analyze(ia)
    before = api.result(ia)
    assert before["scale"]["mm_per_px"] == pytest.approx(0.5)
    r = put_scale(api, ia, {"method": "paper", "paper_mm": [297, 420]})       # A3 → 297/420 mm/px
    assert r.status_code == 200 and r.get_json()["job_id"], r.get_json()
    view = api.job(r.get_json()["job_id"])
    assert view["status"] == "done", view
    after = api.result(ia)
    assert after["scale"]["mm_per_px"] == pytest.approx(297.0 / 420)
    assert after["scale"]["source"] == "용지 가정(297 × 420 mm)"
    assert len(after["rows"]) == len(before["rows"])
    assert api.info(ia)["status"] == "analyzed"


def test_화면_같은_폴더에_적용_크기가_다른_사진(api, tmp_path):
    folder = os.path.join(str(tmp_path), "사진")
    src = photo(folder, "가 A4 420.png", (594, 420), dpi=600)
    big = photo(folder, "나 A4 840.png", (1188, 840), index=2)
    square = photo(folder, "다 정사각.png", (600, 600), dpi=300, index=3)
    nosize = photo(folder, "라 크기 모름.png", (594, 420), index=4)
    ids = api.open(src, big, square, nosize)
    i_src, i_big, i_sq, i_no = ids
    api.session.images[i_no].file_info["size_px"] = None        # 파일 머리에서 크기를 읽지 못한 사진(읽기 전)
    assert put_scale(api, i_src, {"method": "paper", "paper_mm": [182, 257]}).status_code == 200
    r = api.post("/api/images/%s/scale/apply-folder" % i_src, {"base_version": api.version(i_src)})
    assert r.status_code == 200, r.get_json()
    out = r.get_json()
    assert out["applied"] == 2
    assert [(x["id"], x["code"]) for x in out["skipped"]] == [(i_no, "paper_no_size")]
    assert out["skipped"][0]["reason"] == TEXT["paper_no_size"][0]
    s_big = api.info(i_big)["scale"]
    assert s_big["method"] == "paper" and s_big["from"] == "folder" and s_big["applied_from"] == "가 A4 420.png"
    assert s_big["paper_mm"] == [182.0, 257.0] and s_big["size_px"] == [840, 1188]
    assert s_big["mm_per_px"] == pytest.approx(182.0 / 840)
    assert s_big["source"] == "용지 가정(182 × 257 mm) · '가 A4 420.png'에서 가져옴"
    assert api.info(i_big)["scale_warnings"] == []
    info_sq = api.info(i_sq)
    assert info_sq["scale"]["mm_per_px"] == pytest.approx(182.0 / 600)
    assert codes(info_sq["scale_warnings"]) == ["paper_dpi", "paper_ratio"]       # 300 dpi 와 다르고, 비도 다름
    assert api.info(i_no)["scale"]["from"] == "auto"                                # 건너뛴 사진은 그대로
    # 적용은 사진마다 기록에 남고 되돌리면 자동 A4 로 돌아갑니다
    assert api.info(i_big)["history"]["undo_text"] == "축척 바꾸기(같은 폴더에 적용)"
    assert api.undo(i_big).status_code == 200
    s = api.info(i_big)["scale"]
    assert (s["from"], s["mm_per_px"]) == ("auto", pytest.approx(210.0 / 840))
    # 다시 적용해도 같은 축척인 사진은 건너뜁니다(기록을 늘리지 않음)
    r = api.post("/api/images/%s/scale/apply-folder" % i_src, {"base_version": api.version(i_src)})
    assert r.get_json()["applied"] == 1


def test_화면_읽기_전에_파일이_바뀌면_용지_축척을_새_크기로(api, tmp_path):
    folder = os.path.join(str(tmp_path), "사진")
    a = photo(folder, "가.png", (594, 420))
    b = photo(folder, "나.png", (594, 420), index=2)
    ia, ib = api.open(a, b)
    assert put_scale(api, ia, {"method": "paper", "paper_mm": [182, 257]}).status_code == 200
    assert api.info(ia)["scale"]["mm_per_px"] == pytest.approx(182.0 / 420)
    # 읽기 전에 두 파일을 크기가 다른 사진으로 바꿉니다(가: A4 840, 나: 4:3 + 300 dpi)
    photo(folder, "가.png", (1188, 840))
    photo(folder, "나.png", (300, 400), dpi=300, index=2)
    api.load(ia)
    s = api.info(ia)["scale"]
    assert (s["from"], s["paper_mm"], s["size_px"]) == ("input", [182.0, 257.0], [840, 1188])
    assert s["mm_per_px"] == pytest.approx(182.0 / 840)
    # 되돌리면 새 파일의 처음 축척(자동 A4, 새 크기)
    assert api.undo(ia).status_code == 200
    s = api.info(ia)["scale"]
    assert (s["from"], s["mm_per_px"]) == ("auto", pytest.approx(210.0 / 840))
    api.load(ib)
    s = api.info(ib)["scale"]
    assert (s["method"], s["from"]) == ("dpi", "file") and s["mm_per_px"] == pytest.approx(25.4 / 300, rel=1e-4)


def _sheet3(path):
    from openpyxl import load_workbook
    wb = load_workbook(path)
    rows = [list(r) for r in wb.worksheets[2].iter_rows(values_only=True)]
    return rows


def test_화면_내보내기_분석_조건에_용지_기록(api, tmp_path):
    folder = os.path.join(str(tmp_path), "사진")
    a = photo(folder, "A4 600dpi.png", (594, 420), dpi=600)
    b = photo(folder, "4대3.png", (420, 560), dpi=600, index=2)
    ia, ib = api.open(a, b)
    for i in (ia, ib):
        api.load(i)
    assert put_scale(api, ib, {"method": "paper", "paper_mm": [210, 297]}).status_code == 200
    for i in (ia, ib):
        api.analyze(i)
    out = api.done(api.post("/api/export"))
    with open(os.path.join(out["folder"], "분석조건.json"), encoding="utf-8") as f:
        record = json.load(f)
    by_name = {im["name"]: im["scale"] for im in record["images"]}
    sa, sb = by_name["A4 600dpi.png"], by_name["4대3.png"]
    assert sa["method"] == "paper" and sa["source"] == A4_SOURCE
    assert sa["paper_mm"] == [210.0, 297.0] and sa["size_px"] == [420, 594]
    assert [w["code"] for w in sa["warnings"]] == ["paper_dpi"]
    assert sb["source"] == A4_SOURCE and sb["size_px"] == [560, 420]
    assert [w["code"] for w in sb["warnings"]] == ["paper_dpi", "paper_ratio"]
    # 결과표에는 주의를 넣지 않습니다(분석 조건 기록에만)
    with open(os.path.join(out["folder"], "개체별_결과.csv"), encoding="utf-8-sig") as f:
        assert "주의" not in f.readline()
    rows = _sheet3(os.path.join(out["folder"], "개체별_결과.xlsx"))
    got = {(r[0], r[1]): r[2] for r in rows[1:] if r and r[1]}
    assert got[("A4 600dpi.png", "축척 출처")] == A4_SOURCE
    assert got[("A4 600dpi.png", "축척 방법")] == "paper"
    assert got[("A4 600dpi.png", "축척 용지 크기(가로×세로 mm)")] == "210 × 297"
    assert got[("A4 600dpi.png", "축척 사진 크기(가로×세로 px)")] == "420 × 594"
    assert got[("A4 600dpi.png", "축척(mm/px)")] == pytest.approx(0.5)
    assert got[("A4 600dpi.png", "축척 주의")] == sa["warnings"][0]["message"]
    assert got[("4대3.png", "축척 사진 크기(가로×세로 px)")] == "560 × 420"
    assert got[("4대3.png", "축척 주의")] == " ".join(w["message"] for w in sb["warnings"])


# ---------------------------------------------------------------------------
# 재수정(2026-12-21, 독립 검증 V1 의 지적)
# V1-01: 용지 축척인 사진에 파일 dpi 는 없고 EXIF dpi 만 있으면, 두 mm/px 를 같은 1 % 규칙으로 견주어 다르면 '알림'
#        (paper_exif_dpi: 두 값 + 'EXIF 후보' 옆 [이 값 쓰기] 안내, 72·96 이면 기본값 안내), 1 % 안이면 출처 글에
#        'EXIF dpi와 맞음'을 덧붙입니다. EXIF 는 이 앱에서 '참고 값'이라 바탕의 EXIF 알림(exif_dpi)과 같은 '알림'으로 둡니다.
#        분석 조건의 '축척 주의'와 명령줄의 '주의' 줄(paper_warnings)에는 넣지 않습니다.
# V1-02: 읽기 전 사진에서 [파일 값 쓰기](from 'file')를 고른 뒤 파일이 바뀌면 새 파일의 dpi 로 다시 정합니다
#        (새 파일에 쓸 수 있는 dpi 가 없으면 새 파일의 처음 축척). 자동 A4 로 바뀌지 않습니다.
# V1-03: 용지 축척의 주의 둘(paper_dpi·paper_ratio)을 QA 그림 주의 줄에도 적습니다(CLAUDE.md '주의·경고는 화면과
#        QA 그림에'). 글은 plantimg.export.SCALE_QA_BANNERS 의 짧은 글이고, 결과 경고의 주의 줄보다 앞에 둡니다.
# ---------------------------------------------------------------------------

def exif_gap(exif):
    """|용지 mm/px ÷ EXIF dpi 의 mm/px − 1|(420 × 594 사진의 A4 가정 0.5 mm/px). 파일 dpi 와 같은 식을 시험 안에서 셉니다."""
    return abs(0.5 / (25.4 / float(exif)) - 1.0)


@pytest.mark.parametrize("exif, match", [(50.8, True), (51.3, True), (51.31, False), (50.3, True), (50.29, False),
                                         (300, False), (600, False)])
def test_V1_01_용지_축척은_EXIF_dpi_와도_견줌(exif, match):
    assert (exif_gap(exif) <= 0.01) == match
    s = initial_scale(fi([420, 594], exif=[float(exif), float(exif)]))
    assert (s["method"], s["from"], s["mm_per_px"]) == ("paper", "auto", 0.5)
    assert paper_warnings(s) == []                      # 분석 조건·명령줄의 '주의'(파일 dpi·비)는 그대로입니다
    warns = scale_warnings(s)
    if match:
        assert s["source"] == A4_SOURCE + " · EXIF dpi와 맞음"
        assert warns == []
        return
    assert s["source"] == A4_SOURCE
    assert codes(warns) == ["paper_exif_dpi"]
    w = warns[0]
    assert (w["level"], w["kind"], w["banner"]) == ("info", "알림", "")
    assert w["message"] == ("용지 가정 축척은 0.5000 mm/px이고 EXIF에 적힌 dpi(%s)로는 %s mm/px입니다."
                            % (SS._fmt_dpi(exif), SS._fmt_mm(25.4 / exif)))
    assert w["advice"] == "EXIF의 dpi가 맞으면 'EXIF 후보' 옆 [이 값 쓰기]를 눌러 주십시오."
    assert w["details"]["exif_dpi"] == float(exif)
    assert w["details"]["exif_mm_per_px"] == pytest.approx(25.4 / exif)
    for key in ("message", "advice"):
        assert "!" not in w[key]
        w[key].encode("cp949")
    assert len(re.findall(r"[다오]\.", w["message"] + " " + w["advice"])) == 2


@pytest.mark.parametrize("exif", [72, 96])
def test_V1_01_EXIF_dpi_가_72_96_이면_기본값_안내(exif):
    w = scale_warnings(initial_scale(fi([420, 594], exif=[float(exif), float(exif)])))
    assert codes(w) == ["paper_exif_dpi"]
    assert w[0]["advice"] == "72·96 dpi는 흔한 기본값이라 스캔한 dpi와 같을 때만 'EXIF 후보' 옆 [이 값 쓰기]를 눌러 주십시오."


def test_V1_01_파일_dpi_가_있거나_EXIF_를_쓸_수_없으면_EXIF_는_견주지_않음():
    # 파일 dpi 가 있으면 그것만 견줍니다(바탕의 EXIF 알림도 파일 dpi 가 없을 때만 나왔습니다)
    s = initial_scale(fi([420, 594], dpi=50.8, exif=[300.0, 300.0]))
    assert s["source"] == A4_SOURCE + " · 파일 dpi와 맞음" and scale_warnings(s) == []
    # 가로·세로가 다르거나 범위 밖인 EXIF dpi 는 견주지 않습니다
    for exif in ([300.0, 200.0], [0.5, 0.5], [200000.0, 200000.0]):
        s = initial_scale(fi([420, 594], exif=exif))
        assert s["source"] == A4_SOURCE and scale_warnings(s) == [], exif
    # 사용자가 넣은 용지에도 같은 알림이 붙습니다(비가 맞는 사진)
    s = build_scale({"method": "paper", "paper_mm": [182, 257]}, fi([420, 593], exif=[300.0, 300.0]))
    assert codes(scale_warnings(s)) == ["paper_exif_dpi"] and paper_warnings(s) == []
    # 용지가 아닌 축척은 예전과 같습니다(축척 없음이면 바탕의 EXIF 알림)
    none = initial_scale(fi([400, 300], exif=[300.0, 300.0]))
    assert codes(scale_warnings(none)) == ["no_scale", "exif_dpi"]


def test_V1_01_화면_EXIF_dpi_만_있는_A4_비_JPEG(api, tmp_path):
    from test_app_review_fixes import jpeg_with_exif_dpi
    folder = os.path.join(str(tmp_path), "사진")
    os.makedirs(folder)
    rgb = np.full((594, 420, 3), 30, np.uint8)
    rgb[200:300, 150:250] = 220
    path = os.path.join(folder, "A4 EXIF 300.jpg")
    jpeg_with_exif_dpi(path, rgb, 300)
    (i,) = api.open(path)
    info = api.info(i)
    s = info["scale"]
    assert (s["method"], s["from"], s["source"]) == ("paper", "auto", A4_SOURCE)
    assert s["file"]["dpi"] is None and s["file"]["exif_dpi"] == [300.0, 300.0]
    assert codes(info["scale_warnings"]) == ["paper_exif_dpi"]
    assert "EXIF에 적힌 dpi(300)로는 0.08467 mm/px" in info["scale_warnings"][0]["message"]
    # 'EXIF 후보' 옆 [이 값 쓰기]를 누르면 EXIF 값으로 바뀌고 알림이 없어집니다
    r = put_scale(api, i, {"method": "dpi", "from": "exif"})
    assert r.status_code == 200, r.get_json()
    assert r.get_json()["scale"]["from"] == "exif" and r.get_json()["scale"]["mm_per_px"] == pytest.approx(25.4 / 300)
    assert "paper_exif_dpi" not in codes(api.info(i)["scale_warnings"])


def test_V1_02_rebase_파일_값을_고른_용지_사진은_새_파일의_dpi로():
    old, new = fi([420, 594], dpi=600), fi([420, 594], dpi=300)
    assert initial_scale(old)["from"] == "auto"
    chosen = build_scale({"method": "dpi", "dpi": None}, old)
    assert chosen["from"] == "file"
    s = SS._rebase_scale(chosen, old, new)
    assert (s["method"], s["from"]) == ("dpi", "file") and s["mm_per_px"] == pytest.approx(25.4 / 300)
    assert s["file"] == new and s["source"] == "파일(PNG pHYs 청크)"
    # 새 파일에 쓸 수 있는 dpi 가 없으면 자동 용지 가정을 뺀 처음 축척(바탕과 같이 축척 없음). 사용자가 용지 가정 대신
    # 파일의 값을 고른 사진이므로 A4 비인 새 파일이어도 자동 A4 로 되돌아가지 않습니다
    s = SS._rebase_scale(chosen, old, fi([840, 1188]))
    assert (s["method"], s["from"]) == ("none", "none") and s["file"]["size_px"] == [840, 1188]
    s = SS._rebase_scale(chosen, old, fi([840, 1188], dpi=200000))         # 범위 밖 dpi 도 쓰지 않음
    assert s["method"] == "none"
    # EXIF 후보를 고른 축척도 같습니다: 새 파일의 EXIF, 없으면 자동 용지 가정을 뺀 처음 축척
    ex_old = fi([420, 594], exif=[300.0, 300.0])
    ex = build_scale({"method": "dpi", "from": "exif"}, ex_old)
    s = SS._rebase_scale(ex, ex_old, fi([420, 594], exif=[150.0, 150.0]))
    assert (s["from"], s["mm_per_px"]) == ("exif", pytest.approx(25.4 / 150))
    s = SS._rebase_scale(ex, ex_old, fi([420, 594]))
    assert s["method"] == "none"
    s = SS._rebase_scale(ex, ex_old, fi([420, 594], dpi=300))
    assert (s["from"], s["mm_per_px"]) == ("file", pytest.approx(25.4 / 300))
    # 자동 A4 를 그대로 둔 사진은 예전처럼 새 파일의 처음 축척(자동 A4)입니다
    s = SS._rebase_scale(initial_scale(old), old, fi([840, 1188]))
    assert (s["method"], s["from"]) == ("paper", "auto") and s["mm_per_px"] == pytest.approx(0.25)
    # 처음 축척이 파일 dpi 였던 사진(4:3)은 예전처럼 새 파일의 처음 축척입니다
    old43 = fi([400, 300], dpi=600)
    s = SS._rebase_scale(initial_scale(old43), old43, fi([400, 300], dpi=300))
    assert (s["from"], s["mm_per_px"]) == ("file", pytest.approx(25.4 / 300))


def test_V1_02_화면_읽기_전에_파일_값을_고르고_파일이_바뀌면_새_파일의_dpi(api, tmp_path):
    folder = os.path.join(str(tmp_path), "사진")
    a = photo(folder, "A4 600.png", (594, 420), dpi=600)
    (i,) = api.open(a)
    assert api.info(i)["scale"]["from"] == "auto"
    r = put_scale(api, i, {"method": "dpi", "dpi": None})                  # [파일 값 쓰기]
    assert r.status_code == 200 and r.get_json()["scale"]["from"] == "file"
    st = os.stat(a)
    photo(folder, "A4 600.png", (594, 420), dpi=300)                       # 같은 크기, dpi 만 300
    os.utime(a, ns=(st.st_atime_ns, st.st_mtime_ns + 2_000_000_000))
    api.load(i)
    info = api.info(i)
    s = info["scale"]
    assert (s["method"], s["from"]) == ("dpi", "file")
    assert s["mm_per_px"] == pytest.approx(25.4 / 300, rel=1e-4)
    assert info["scale_warnings"] == []


def test_V1_03_QA_그림_주의_줄의_용지_주의_글():
    import plantimg.export as EX
    assert set(EX.SCALE_QA_BANNERS) == {"paper_dpi", "paper_ratio"}
    for text in EX.SCALE_QA_BANNERS.values():
        assert 0 < len(text) <= 40 and "!" not in text and not text.startswith("주의")
        text.encode("cp949")
    s = build_scale({"method": "paper", "paper_mm": [216, 279]}, fi([1654, 2339], dpi=600))
    it = {"result": {"warnings": [{"code": "no_scale", "banner": "결과 경고"}]}, "scale": SS._scale_record(s)}
    assert EX._qa_banner(it) == [EX.SCALE_QA_BANNERS["paper_dpi"], EX.SCALE_QA_BANNERS["paper_ratio"], "결과 경고"]
    plain = {"result": {"warnings": []}, "scale": SS._scale_record(initial_scale(fi([800, 600], dpi=300)))}
    assert EX._qa_banner(plain) is None                 # 다른 축척은 예전과 같습니다
    assert EX._qa_banner({"result": {"warnings": []}}) is None


def test_V1_03_화면_내보내기_QA_그림에_용지_주의(api, tmp_path, monkeypatch):
    import plantimg.export as EX
    seen = {}
    real = EX.draw_qa

    def spy(*args, **kwargs):
        img = real(*args, **kwargs)
        seen.setdefault("banners", []).append(kwargs.get("banner"))
        return img

    monkeypatch.setattr(EX, "draw_qa", spy)
    folder = os.path.join(str(tmp_path), "사진")
    a = photo(folder, "가 A4 600dpi.png", (594, 420), dpi=600)
    b = photo(folder, "나 4대3.png", (420, 560), dpi=600, index=2)
    c = photo(folder, "다 A4 dpi없음.png", (1188, 840), index=3)
    ia, ib, ic = api.open(a, b, c)
    for i in (ia, ib, ic):
        api.load(i)
    assert put_scale(api, ib, {"method": "paper", "paper_mm": [210, 297]}).status_code == 200
    for i in (ia, ib, ic):
        api.analyze(i)
    api.done(api.post("/api/export"))
    assert seen["banners"] == [[EX.SCALE_QA_BANNERS["paper_dpi"]],
                               [EX.SCALE_QA_BANNERS["paper_dpi"], EX.SCALE_QA_BANNERS["paper_ratio"]],
                               None]
