"""Phase 9b 독립 검증(V1·V2)의 지적을 고친 것을 확인합니다(2026-12-21 재수정).

지적 번호와 시험
- V1-02  docs/SPEC.md 10장의 카메라 줄이 분석 조건 기록(축척 파일 정보 scale.file)에는 카메라 사진일 때만 exif_camera 를
         적는다는 것을 밝힙니다(코드는 그대로: 카메라가 아니면 키가 없음, 결정 F1-2).
- V1-03  [결과 폴더 열기]가 받는 서버 오류(unknown_export)의 할 일 글이 새 단추 이름을 씁니다(P8-26).
- V2-9b-01  '붙은 물체 분리'를 켜면 thin_removed_objects 의 수를 '까락·지경 제거 없이 같은 설정으로 분석한 결과 물체'와
         견주어 정확히 셉니다(전에는 제거 전 조각 하나를 물체 하나로 보는 근사).
- V2-9b-02  화면 인스펙터의 권고에 'QA 그림에서'가 나오지 않습니다(화면에는 QA 그림이 없음). 엔진·내보낸 파일의 글은 그대로입니다.

장면은 모두 이 파일과 tests/unit/test_pipeline_scan_warnings_9b.py 안에서 만든 합성 장면입니다(사용자 사진이 아닙니다).
기대값의 출처
- 글: 이 시험 안에 적은 글(고친 뜻을 글자 그대로 봄)과 plantimg/app/static/index.html 의 단추 글.
- 사라진 물체 수: 같은 마스크를 까락·지경 제거 없이(세기 0) 분석한 결과(공개 함수 separate_objects)와, 제거한 결과를 이 시험
  안에서 픽셀로 견준 수. 먼지 기준(10번째 넓이 × 0.1)은 W(5) 의 약속입니다.

이 파일의 시험은 고치기 전 판(f9eb4bf)에서 실패하고 고친 뒤 통과합니다(작업 보고에 실행 출력).
"""

import os
import re
import sys

import cv2
import numpy as np
import pytest

from plantimg import pipeline
from plantimg.api import write_image
from plantimg.pipeline import analyze_image, separate_objects
from tests.unit.test_pipeline_warning_text import one_meaning_problems, sentences

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from test_app_api import Api, make_app  # noqa: E402
import test_pipeline_scan_warnings_9b as W9  # noqa: E402
from test_pipeline_scan_warnings import check_new_text, remnant_scene  # noqa: E402

GRAIN = (200, 180, 120)
THIN4 = {"thin_iterations": 4, "thin_kernel": "disk"}


def read_doc(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return f.read()


# ---------------------------------------------------------------------------
# V1-02: SPEC 10장의 exif_camera 줄
# ---------------------------------------------------------------------------

def test_V1_02_SPEC_10장은_분석_조건_기록에_카메라일_때만_적는다고_밝힌다():
    spec = read_doc("docs", "SPEC.md")
    (line,) = [ln for ln in spec.splitlines() if ln.startswith("- 카메라 사진의 EXIF dpi(")]
    assert "`exif_camera`" in line
    assert "`scale.file`" in line and "카메라 사진일 때만" in line, line
    # 코드가 그 글과 같은지(결정 F1-2): 카메라가 아니면 축척 파일 정보에 키가 없고, 카메라면 글이 있습니다.
    from plantimg.app import session as SS
    from plantimg.app.session import initial_scale
    res = {"dpi": None, "format": "JPEG", "source": "", "raw": None, "raw_unit": None, "note": "",
           "exif_dpi": (300.0, 300.0)}
    scanner = initial_scale(SS._file_info(res, [400, 300], None))
    camera = initial_scale(SS._file_info(res, [400, 300], "OLYMPUS CORPORATION TG-6"))
    assert "exif_camera" not in scanner["file"]
    assert camera["file"]["exif_camera"] == "OLYMPUS CORPORATION TG-6"


# ---------------------------------------------------------------------------
# V1-03: 결과 폴더 열기 오류의 할 일 글
# ---------------------------------------------------------------------------

def reveal_button_text():
    html = read_doc("plantimg", "app", "static", "index.html")
    m = re.search(r'<button[^>]*id="reveal-button"[^>]*>([^<]*)</button>', html)
    assert m, "index.html 에 reveal-button 이 없습니다"
    return m.group(1).strip()


def test_V1_03_내보내기_기록을_못_찾으면_결과_폴더_열기_단추_이름으로_안내한다(tmp_path):
    assert reveal_button_text() == "결과 폴더 열기"
    api = Api(make_app(tmp_path))
    try:
        for body in ({"export_id": "no-such"}, {"export_id": "e99"}):
            r = api.post("/api/reveal", body)
            assert r.status_code == 404
            err = r.get_json()["error"]
            assert err["code"] == "unknown_export"
            assert err["message"] == "이 내보내기 기록을 찾지 못했습니다."
            assert err["advice"] == "다시 내보낸 뒤 [결과 폴더 열기]를 눌러 주십시오.", err["advice"]
            assert "[%s]" % reveal_button_text() in err["advice"]
    finally:
        api.session.close()


# ---------------------------------------------------------------------------
# V2-9b-02: 화면 인스펙터의 권고에 'QA 그림'이 없음
# ---------------------------------------------------------------------------

SCREEN = {
    "edge_removed_largest": ("[뺀 물체 보기]를 켜고 '테두리' 표시가 붙은 물체를 확인해 주십시오. "
                             "낟알의 까락·지경이 사진 테두리에 닿았다면 '가장자리 물체 제외'를 꺼 주십시오. "
                             "값은 보정하지 않았습니다."),
    "thin_fragments": ("'자세히'에 적힌 번호의 물체를 사진에서 확인해 주십시오. "        # 마무리 재수정 VA-02
                       "낟알이 아닌 조각(지경·까락 끝이나 비닐 조각)이면 그 번호를 빼 주십시오. "
                       "값은 보정하지 않았습니다."),
    "thin_removed_objects": ("사진에서 윤곽선 없이 남은 물체를 확인해 주십시오. "
                             "재야 할 물체가 사라졌으면 까락·지경 제거 세기를 낮춰 주십시오. "
                             "값은 보정하지 않았습니다."),
}


def stick_dust_scene():
    """W9.dust_scene 과 같은 꼴(낟알 12, 먼지 40, 8 × 120 막대): 원형 세기 4 면 막대가 결과에서 사라집니다."""
    return W9.dust_scene()


def test_V2_9b_02_새_경고의_화면_권고는_화면에서_할_수_있는_일만_적는다(tmp_path):
    from plantimg.app import session as SS
    for code, text in SCREEN.items():
        assert SS.SCREEN_ADVICE.get(code) == text, code
        assert "QA" not in text
        assert sentences(text) == 3 and text.endswith("값은 보정하지 않았습니다.")
        assert one_meaning_problems(text) == [], text
        assert "!" not in text
        text.encode("cp949")
    # '뺀 물체 보기'·'가장자리 물체 제외' 는 화면에 있는 이름입니다.
    html = read_doc("plantimg", "app", "static", "index.html")
    assert ">뺀 물체 보기</button>" in html and ">가장자리 물체 제외</span>" in html

    folder = os.path.join(str(tmp_path), "낟알 (합성)")
    os.makedirs(folder)
    scenes = {"edge_removed_largest": ("테두리에 닿은 까락.png", W9.awn_edge_scene(), None),
              "thin_fragments": ("잘린 지경.png", W9.pedicel_scene(), dict(THIN4)),
              "thin_removed_objects": ("막대와 먼지.png", stick_dust_scene(), dict(THIN4))}
    api = Api(make_app(tmp_path))
    try:
        for code, (name, rgb, settings) in scenes.items():
            path = os.path.join(folder, name)
            write_image(path, np.ascontiguousarray(rgb))
            (pid,) = api.open(path)
            api.analyze(pid, settings=settings) if settings else api.analyze(pid)
            (w,) = [x for x in api.result(pid)["warnings"] if x["code"] == code]
            assert w["kind"] == "주의"
            assert w["advice"] == SCREEN[code], (code, w["advice"])
            # 엔진의 글(QA 그림·내보낸 파일에 쓰는 글)은 그대로이고, message·banner 도 엔진 글 그대로입니다.
            engine = analyze_image(rgb, auto=True, recipe="종자", settings=settings)
            (e,) = [x for x in engine["warnings"] if x["code"] == code]
            assert e["advice"].startswith("QA 그림에서 ") and e["advice"] != w["advice"]
            assert (w["message"], w["banner"]) == (e["message"], e["banner"])
    finally:
        api.session.close()


# ---------------------------------------------------------------------------
# V2-9b-01: 분리를 켰을 때 thin_removed_objects 의 수
# ---------------------------------------------------------------------------

def split_band_scene():
    """독립 검증 V2 의 재현 장면(split_band.py): 위 테두리의 3 px 띠(스캐너 여백 꼴)에 끝이 닿은 가는 낟알(세로, 폭 약
    7 px) 하나와 홀로 놓인 낟알 셋. 분리를 켜면 가는 낟알이 띠에서 갈라져 결과 물체(282 px)가 되고, 원형 세기 4 의
    제거로 띠와 함께 통째로 지워집니다."""
    H, W = 260, 400
    yy, xx = np.mgrid[:H, :W]
    rgb = np.full((H, W, 3), 20, np.uint8)
    for cy, cx in ((120, 80), (120, 300), (210, 200)):
        rgb[((yy - cy) / 16.0) ** 2 + ((xx - cx) / 45.0) ** 2 < 1] = GRAIN
    rgb[0:3, :] = GRAIN
    rgb[((yy - 27) / 26.0) ** 2 + ((xx - 200) / 3.5) ** 2 < 1] = GRAIN
    return rgb


def lost_by_pixels(mask, settings):
    """정의를 이 시험 안에서 따로 셉니다(분리 켬).

    - 제거하지 않은 결과: 같은 마스크·같은 설정을 세기 0 으로 분석한 결과 물체(공개 함수 separate_objects).
    - 물체 O 의 제 픽셀: O 의 픽셀 가운데 O 의 첫 픽셀(래스터 순서)이 든 제거 전 8-연결 조각에 든 것(구멍 메우기로 O 에
      들어간 다른 조각은 뺌).
    - 사라짐: 제 픽셀 가운데 제거 뒤에 남았고(제거한 마스크) 제거한 결과의 물체에 든 것이 하나도 없음(제거로 지워진 픽셀이
      다른 결과 물체의 메운 구멍에 든 것은 세지 않음). 그 가운데 제 픽셀이 제거 뒤 하나도 남지 않은 것이 '통째로', 남은
      것이 '남은 부분이 결과에 들지 못함'.
    - 먼지: 제거하지 않은 결과 물체가 10개 이상이면 넓이가 10번째 넓이의 0.1배보다 작은 물체(세지 않음).
    돌려주는 값: (제거한 결과, 통째로, 남은 부분, 먼지, 제거하지 않은 결과 물체 수)
    """
    plain = separate_objects(mask, recipe="종자", settings=dict(settings, thin_iterations=0))
    thin = separate_objects(mask, recipe="종자", settings=settings)
    thinned, _ = pipeline._remove_thin_by_piece(mask, settings["thin_iterations"], settings["thin_kernel"])
    _, cc0 = cv2.connectedComponents(mask.view(np.uint8), connectivity=8)
    lab0 = plain["labels"]
    final = (thin["labels"] > 0) & thinned
    n_obj = int(lab0.max())
    area0 = np.bincount(lab0.ravel(), minlength=n_obj + 1)
    ref = np.sort(area0[1:])[::-1][9] if n_obj >= 10 else None
    whole = faded = dust = 0
    for k in range(1, n_obj + 1):
        ys, xs = np.nonzero(lab0 == k)
        first = np.lexsort((xs, ys))[0]
        own = (lab0 == k) & (cc0 == cc0[ys[first], xs[first]])
        if final[own].any():
            continue
        if ref is not None and area0[k] < ref * 0.1:
            dust += 1
        elif thinned[own].any():
            faded += 1
        else:
            whole += 1
    return thin, whole, faded, dust, n_obj


def split_mask(seed):
    """맞닿은 낟알 덩어리(분리 대상), 큰 낟알에 붙은 가는 낟알, 테두리 띠에 닿은 가는 낟알, 고리, 먼지를 섞은 무작위 마스크."""
    rng = np.random.default_rng(seed)
    H, W = int(rng.integers(200, 280)), int(rng.integers(280, 380))
    m = np.zeros((H, W), np.uint8)
    for _ in range(int(rng.integers(3, 7))):                       # 맞닿은 두세 알
        cx, cy = int(rng.integers(40, W - 40)), int(rng.integers(30, H - 30))
        ang = float(rng.integers(0, 180))
        for j in range(int(rng.integers(2, 4))):
            dx = int(j * rng.integers(24, 34) * np.cos(np.deg2rad(ang)))
            dy = int(j * rng.integers(24, 34) * np.sin(np.deg2rad(ang)))
            cv2.ellipse(m, (cx + dx, cy + dy), (int(rng.integers(12, 20)), int(rng.integers(7, 11))), ang, 0, 360, 1, -1)
    for _ in range(int(rng.integers(1, 4))):                       # 큰 낟알에 붙은 가는 낟알(폭 3~8 px)
        cx, cy = int(rng.integers(40, W - 40)), int(rng.integers(30, H - 30))
        cv2.ellipse(m, (cx, cy), (20, 11), 0, 0, 360, 1, -1)
        cv2.ellipse(m, (cx + 24, cy), (14, int(rng.integers(2, 5))), float(rng.integers(-30, 30)), 0, 360, 1, -1)
    if rng.random() < 0.6:                                         # 테두리 띠와 거기에 닿은 가는 낟알
        m[0:int(rng.integers(2, 5)), :] = 1
        x = int(rng.integers(30, W - 30))
        cv2.ellipse(m, (x, 26), (int(rng.integers(2, 5)), 24), 0, 0, 360, 1, -1)
    for _ in range(int(rng.integers(0, 3))):                       # 고리(안에 조각)
        cx, cy = int(rng.integers(40, W - 40)), int(rng.integers(40, H - 40))
        cv2.ellipse(m, (cx, cy), (30, 22), 0, 0, 360, 1, int(rng.integers(3, 8)))
        cv2.circle(m, (cx, cy), int(rng.integers(2, 6)), 1, -1)
    for _ in range(int(rng.integers(0, 30))):                      # 먼지
        x, y = int(rng.integers(0, W - 20)), int(rng.integers(0, H - 3))
        m[y:y + 2, x:x + int(rng.integers(6, 16))] = 1
    return m > 0


def split_settings(seed):
    rng = np.random.default_rng(5000 + seed)
    return {"split": True, "fill": bool(seed % 2), "exclude_edges": bool((seed // 2) % 2),
            "min_area_px": int(rng.choice([4, 20, 60, 150])), "thin_iterations": int(rng.integers(2, 6)),
            "thin_kernel": ("disk", "rect")[(seed // 4) % 2]}


def check_split_case(mask, settings):
    thin, whole, faded, dust, n_plain = lost_by_pixels(mask, settings)
    got = [w for w in thin["warnings"] if w["code"] == "thin_removed_objects"]
    if whole + faded:
        (w,) = got
        d = w["details"]
        assert (d["lost_objects"], d["lost_whole"], d["lost_below_min_area"]) == (whole + faded, whole, faded)
        assert d["lost_small_excluded"] == dust and d["plain_objects"] == n_plain
        assert d["not_result_edge"] is None and d["not_result_in_hole"] is None
        assert w["banner"] == "까락·지경 제거로 물체 %d개가 결과에서 사라졌습니다" % (whole + faded)
    else:
        assert got == [], got[0]["details"]
    return whole + faded, dust


def test_V2_9b_01_분리를_켜면_띠에서_갈라진_가는_낟알이_사라진_것을_센다():
    rgb = split_band_scene()
    plain = analyze_image(rgb, auto=True, recipe="종자", settings={"split": True})
    thin = analyze_image(rgb, auto=True, recipe="종자", settings=dict(THIN4, split=True))
    assert len(plain["rows"]) == 4 and len(thin["rows"]) == 3
    assert sorted(r["Area"] for r in plain["rows"])[0] == 282.0           # 띠에서 갈라진 가는 낟알
    w = W9.the(thin, "thin_removed_objects")
    d = w["details"]
    assert (d["lost_objects"], d["lost_whole"], d["lost_below_min_area"], d["plain_objects"]) == (1, 1, 0, 4)
    assert w["message"].startswith("까락·지경 제거로 최소 면적 이상이던 물체 1개가 결과에서 사라졌습니다. ")
    assert w["banner"] == "까락·지경 제거로 물체 1개가 결과에서 사라졌습니다"
    assert d["definition"] == pipeline.THIN_LOST_DEFINITION_SPLIT
    check_new_text(w)
    # 분리를 끄면 띠와 가는 낟알이 한 조각이고 테두리에 닿으므로 원래 결과에 없었습니다(R-01 그대로, 경고 없음).
    off = analyze_image(rgb, auto=True, recipe="종자", settings=THIN4)
    assert len(off["rows"]) == 3 and "thin_removed_objects" not in W9.codes(off)
    # 값은 그대로입니다: 경고를 세는 방법만 바뀌었고 결과 물체·행은 분리 켬 세기 4 의 것 그대로입니다.
    assert [r["Area"] for r in thin["rows"]] == [r["Area"] for r in plain["rows"] if r["Area"] != 282.0]


@pytest.mark.parametrize("seed", range(20))
def test_V2_9b_01_분리를_켜면_사라진_수는_제거하지_않은_분석의_결과_물체와_픽셀로_견준_수와_같다(seed):
    check_split_case(split_mask(seed), split_settings(seed))


@pytest.mark.parametrize("seed", range(8))
def test_V2_9b_01_G2_의_무작위_장면도_분리를_켜면_같다(seed):
    rng = np.random.default_rng(1000 + seed)
    settings = {"split": True, "fill": bool(seed % 2), "exclude_edges": bool((seed // 2) % 2),
                "min_area_px": int(rng.choice([20, 60, 150])), "thin_iterations": int(rng.integers(2, 6)),
                "thin_kernel": ("disk", "rect")[(seed // 4) % 2]}
    check_split_case(W9._random_mask(seed), settings)


def test_V2_9b_01_무작위_장면이_분리로만_생기는_경우를_실제로_다룬다():
    """위 무작위 시험이 '분리를 켜야 생기는 차이'를 실제로 다루는지 봅니다: 제거 전 조각 하나를 물체 하나로 보면 수가
    달라지는 장면, 먼지를 빼는 장면, 경고가 뜨는 장면이 모두 있어야 합니다(장면이 너무 쉬우면 실패)."""
    seen = {"fired": 0, "dust": 0, "differs_from_pieces": 0}
    for seed in range(20):
        mask, settings = split_mask(seed), split_settings(seed)
        lost, dust = check_split_case(mask, settings)
        seen["fired"] += lost > 0
        seen["dust"] += dust > 0
        # 제거 전 조각 단위로 센 수(분리를 끈 판정)와 다르면 '분리로만 생기는 차이'입니다.
        piece = separate_objects(mask, recipe="종자", settings=dict(settings, split=False))
        by_piece = [w["details"]["lost_objects"] for w in piece["warnings"] if w["code"] == "thin_removed_objects"]
        seen["differs_from_pieces"] += (by_piece[0] if by_piece else 0) != lost
    assert all(v > 0 for v in seen.values()), seen


def test_V2_9b_01_분리를_켜도_제거로_사라진_물체가_없으면_뜨지_않고_값은_그대로다():
    rgb = W9.clump_dust_scene()
    rgb[370:378, 300:420] = 20                                         # 막대를 지우면 사라지는 것은 먼지뿐
    plain = analyze_image(rgb, auto=True, recipe="종자", settings={"split": True})
    thin = analyze_image(rgb, auto=True, recipe="종자", settings=dict(THIN4, split=True))
    assert len(plain["rows"]) == 52 and len(thin["rows"]) == 12
    assert "thin_removed_objects" not in W9.codes(thin)
    assert thin["timings_s"]["separate_objects.thin_lost_split"] >= 0


def test_V2_9b_01_분리를_켜면_남은_부분이_결과에_들지_못한_물체도_센다():
    """test_pipeline_scan_warnings 의 V2-01 장면(원형 세기 11 뒤 작은 타원의 남은 부분이 최소 면적 800 px 에 걸림)을
    분리를 켜고 분석합니다. 분리를 켜면 세는 단위가 결과 물체이므로 첫 문장은 '물체', 괄호 안은 '결과 물체에 들지 못한'."""
    rgb = remnant_scene()
    settings = {"thin_iterations": 11, "thin_kernel": "disk", "min_area_px": 800, "split": True}
    plain = analyze_image(rgb, auto=True, recipe="종자", settings=dict(settings, thin_iterations=0))
    r = analyze_image(rgb, auto=True, recipe="종자", settings=settings)
    assert len(plain["rows"]) == 3 and len(r["rows"]) == 2
    w = W9.the(r, "thin_removed_objects")
    d = w["details"]
    assert (d["lost_objects"], d["lost_whole"], d["lost_below_min_area"], d["plain_objects"]) == (1, 0, 1, 3)
    assert d["reference_area_px"] is None and d["small_limit_px"] is None and d["lost_small_excluded"] == 0
    assert w["message"].startswith("까락·지경 제거로 최소 면적 이상이던 물체 1개가 결과에서 사라졌습니다"
                                   "(남은 부분이 결과 물체에 들지 못한 1개 포함). "
                                   "이 세기는 폭이 23 px보다 좁은 부분을 지웁니다. ")
    check_new_text(w)
    # 분리를 끈 글은 그대로입니다(조각 단위, '최소 면적보다 작아 빠진').
    off = analyze_image(rgb, auto=True, recipe="종자", settings=dict(settings, split=False))
    assert W9.the(off, "thin_removed_objects")["message"].startswith(
        "까락·지경 제거로 최소 면적 이상이던 조각 1개가 결과에서 사라졌습니다(남은 부분이 최소 면적보다 작아 빠진 1개 포함). ")


def test_V2_9b_01_제거로_지운_픽셀이_없으면_다시_분석하지_않는다():
    """가는 부분이 없으면(직사각형 둘, 정사각형 세기 1 의 열기가 지우는 픽셀 0) 세기 0 분석과 결과가 같으므로 다시
    분석하지 않습니다(시간 기록에 없음)."""
    rgb = np.full((200, 300, 3), 20, np.uint8)
    rgb[70:130, 20:120] = GRAIN
    rgb[60:140, 170:280] = GRAIN
    r = analyze_image(rgb, auto=True, recipe="종자", settings={"split": True, "thin_iterations": 1, "thin_kernel": "rect"})
    assert r["counts"]["thin_removed_px"] == 0 and len(r["rows"]) == 2
    assert "separate_objects.thin_lost_split" not in r["timings_s"]
    assert "thin_removed_objects" not in W9.codes(r)


def ring_release_mask():
    """얇은 벽 고리(반지름 45, 벽 3 px)가 가는 선(폭 2 px)으로 위 테두리에 이어져 있고, 고리 안에 5 × 5 조각, 홀로 놓인
    낟알 둘. 분리를 켜고 제거하지 않으면 고리는 테두리에 닿아 빠지고 안 조각을 풀어 주어 조각이 결과 물체입니다.
    원형 세기 3 으로 제거하면 선이 지워져 고리가 테두리에서 떨어지고(남은 결과 물체), 안 조각은 지워집니다. 그 자리는
    고리의 메운 구멍이라 제거한 결과의 라벨로는 고리 물체에 듭니다(독립 검증 V2 의 무작위 장면 대조에서 찾은 꼴)."""
    m = np.zeros((200, 300), np.uint8)
    cv2.circle(m, (150, 110), 45, 1, 3)
    m[0:66, 150:152] = 1
    m[108:113, 148:153] = 1
    for cx in (40, 260):
        cv2.ellipse(m, (cx, 150), (25, 12), 0, 0, 360, 1, -1)
    return m > 0


def test_V2_9b_01_제거로_지워진_픽셀은_다른_물체의_메운_구멍에_들어도_남은_것이_아니다():
    mask = ring_release_mask()
    settings = {"split": True, "fill": True, "exclude_edges": True, "min_area_px": 4, "thin_iterations": 3,
                "thin_kernel": "disk"}
    plain = separate_objects(mask, recipe="종자", settings=dict(settings, thin_iterations=0))
    thin = separate_objects(mask, recipe="종자", settings=settings)
    speck = (slice(108, 113), slice(148, 153))
    assert plain["n_objects"] == 3 and thin["n_objects"] == 3
    assert (plain["labels"][speck] > 0).all() and plain["objects"][0]["area_px"] == 25       # 풀려난 안 조각
    thinned, _ = pipeline._remove_thin_by_piece(mask, 3, "disk")
    assert not thinned[speck].any() and (thin["labels"][speck] > 0).all()                    # 지워졌지만 메운 구멍 안
    (w,) = [x for x in thin["warnings"] if x["code"] == "thin_removed_objects"]
    d = w["details"]
    assert (d["lost_objects"], d["lost_whole"], d["lost_below_min_area"], d["plain_objects"]) == (1, 1, 0, 3)
    check_split_case(mask, settings)
