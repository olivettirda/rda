"""까락·지경 제거를 처리 흐름에 넣은 것(SG 2단계, 2026-12-10)의 시험. 장면은 모두 합성입니다.

근거
- 추가 명세 docs/SPEC_추가_SG방식_종자형태.md 4장(까락·지경 제거)과 사용자 결정(2026-12-10 '원형으로', '나머지는
  추천안대로'): 요소 모양 기본값 'disk', 세기 정수 0~15, 기본 0(끔), 다른 후처리보다 먼저 조각마다 구멍을 메운
  모양 F(c) 로 열기, 영상 밖은 배경, 분석 조건에 세기·모양·사라지는 폭.
- 세기 0 이면 이 단계를 부르지 않아 결과가 바탕 커밋(3bf6b07, SG 2단계 앞)과 비트 단위로 같아야 합니다.
  바탕의 지문은 tests/unit/data/pipeline_thin_base.json 에 고정했습니다(tests/unit/thin_scenes.py 의 설명).
"""

import functools
import json
import math
import os

import cv2
import numpy as np
import pytest
from scipy import ndimage

from plantimg import pipeline
from plantimg.api import analyze_image, measure_objects_sg, remove_thin_parts
from plantimg.measure import measure_labels
from plantimg.pipeline import (
    ORDER_DESCRIPTION,
    RECIPE_DEFAULTS,
    SETTING_KEYS,
    THIN_ORDER_DESCRIPTION,
    resolve_settings,
    separate_objects,
)
from plantimg.recipes import RECIPE_DIR, RecipeError, load_recipe
from plantimg.sg import THIN_DEFAULT_KERNEL, THIN_MAX_ITERATIONS

from . import thin_scenes as T

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BASE_JSON = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "pipeline_thin_base.json")
S8 = np.ones((3, 3), dtype=bool)


@functools.lru_cache(maxsize=1)
def paddy():
    return T.paddy_scene()[0]


def thin(n, kernel=THIN_DEFAULT_KERNEL, **more):
    return dict({"thin_iterations": n, "thin_kernel": kernel}, **more)


# ---------------------------------------------------------------------------
# 설정
# ---------------------------------------------------------------------------

def test_설정_키와_세_레시피의_기본값():
    assert SETTING_KEYS[-2:] == ("thin_iterations", "thin_kernel")
    assert SETTING_KEYS[:5] == ("split", "fill", "exclude_edges", "min_area_px", "min_area_mm2")
    assert THIN_DEFAULT_KERNEL == "disk" and THIN_MAX_ITERATIONS == 15
    for name in ("종자", "잎", "줄기 단면"):
        assert RECIPE_DEFAULTS[name]["thin_iterations"] == 0
        assert RECIPE_DEFAULTS[name]["thin_kernel"] == "disk"
        cfg = resolve_settings(name)
        assert cfg["thin_iterations"] == 0 and cfg["thin_kernel"] == "disk"
    # 공개 함수의 인자 기본값은 추가 명세 7장 그대로 'rect' 입니다(흐름의 기본값과 다름).
    import inspect
    assert inspect.signature(remove_thin_parts).parameters["kernel"].default == "rect"


@pytest.mark.parametrize("value", [0, 1, 4, 15, np.int64(7), np.int32(15)])
def test_받는_세기(value):
    cfg = resolve_settings("종자", {"thin_iterations": value})
    assert cfg["thin_iterations"] == int(value) and type(cfg["thin_iterations"]) is int


@pytest.mark.parametrize("value", [-1, 16, 100, True, False, np.bool_(True), 2.0, 4.5, np.float64(3.0), "4", None, [4]])
def test_잘못된_세기는_존댓말_ValueError(value):
    with pytest.raises(ValueError, match=r"thin_iterations.*0 부터 15 까지의 정수여야 합니다"):
        resolve_settings("종자", {"thin_iterations": value})
    with pytest.raises(ValueError, match="thin_iterations"):
        separate_objects(np.ones((5, 5), dtype=bool), "잎", {"thin_iterations": value})


@pytest.mark.parametrize("value", ["rect", "disk", np.str_("disk")])
def test_받는_요소_모양(value):
    cfg = resolve_settings("줄기 단면", {"thin_kernel": value})
    assert cfg["thin_kernel"] == str(value) and type(cfg["thin_kernel"]) is str


@pytest.mark.parametrize("value", ["cross", "RECT", "Disk", "", "원형", None, 1, ["disk"], b"disk"])
def test_잘못된_요소_모양은_존댓말_ValueError(value):
    with pytest.raises(ValueError, match=r"thin_kernel.*'rect'\(정사각형\) 또는 'disk'\(원형\)이어야 합니다"):
        resolve_settings("잎", {"thin_kernel": value})


def test_analyze_image_는_영상을_다루기_전에_잘못된_설정을_알린다():
    rgb = np.zeros((20, 20, 3), dtype=np.uint8)
    with pytest.raises(ValueError, match="thin_iterations"):
        analyze_image(rgb, auto=True, settings={"thin_iterations": 16})
    with pytest.raises(ValueError, match="thin_kernel"):
        analyze_image(rgb, auto=True, settings={"thin_kernel": "cross"})


def test_넘긴_settings_dict_는_바뀌지_않는다():
    given = {"thin_iterations": np.int64(3), "thin_kernel": np.str_("rect")}
    resolve_settings("종자", given)
    assert given == {"thin_iterations": 3, "thin_kernel": "rect"} and isinstance(given["thin_iterations"], np.int64)


def _recipe_file(tmp_path, settings, name="정조 시험.json"):
    with open(os.path.join(RECIPE_DIR, "seed_shape.json"), encoding="utf-8") as f:
        data = json.load(f)
    data["settings"] = settings
    p = tmp_path / name
    p.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return str(p)


def test_레시피_파일이_새_설정을_받고_분석에_쓴다(tmp_path):
    r = load_recipe(_recipe_file(tmp_path, {"thin_iterations": 4, "thin_kernel": "rect"}))
    assert r["settings"] == {"thin_iterations": 4, "thin_kernel": "rect"}
    assert load_recipe()["settings"] == {}                      # '종자 형태' 레시피 파일은 기본값(끔) 그대로
    rgb = T.to_rgb(paddy())
    res = analyze_image(rgb, auto=True, mm_per_px=T.S600, recipe=r["engine_recipe"], settings=r["settings"])
    obj = res["conditions"]["objects"]
    assert (obj["thin_iterations"], obj["thin_kernel"], obj["thin_removed_width_px"]) == (4, "rect", 9)
    assert res["counts"]["thin_removed_px"] > 0


@pytest.mark.parametrize("settings, words", [
    ({"thin_iterations": 16}, "thin_iterations"),
    ({"thin_iterations": 4.0}, "thin_iterations"),
    ({"thin_iterations": "4"}, "thin_iterations"),
    ({"thin_iterations": True}, "thin_iterations"),
    ({"thin_kernel": "cross"}, "thin_kernel"),
    ({"thin_kernel": None}, "thin_kernel"),
])
def test_레시피_파일의_잘못된_까락_설정은_RecipeError(tmp_path, settings, words):
    with pytest.raises(RecipeError, match=words):
        load_recipe(_recipe_file(tmp_path, settings))


# ---------------------------------------------------------------------------
# 세기 0: 바탕과 비트 단위로 같음
# ---------------------------------------------------------------------------

def _check_new_keys_at_zero(res, kernel="disk"):
    """세기 0 결과의 새 키: counts 는 맨 뒤 두 키가 0, 조건은 세기 0·모양·폭 None·순서 그대로."""
    counts = res["counts"]
    assert list(counts)[-2:] == list(T.NEW_COUNT_KEYS)
    assert counts["thin_removed_px"] == 0 and counts["thin_removed_pieces"] == 0
    cond = res["conditions"]
    cond = cond["objects"] if isinstance(cond.get("objects"), dict) else cond
    assert cond["thin_iterations"] == 0 and cond["thin_kernel"] == kernel
    assert cond["thin_removed_width_px"] is None and cond["thin_removed_width_mm"] is None
    assert cond["order"] == ORDER_DESCRIPTION
    assert "thin" not in res["timings_s"]


def test_세기_0_결과는_바탕_커밋의_지문과_같다():
    """(다) 합성 장면 100 조합(세 레시피 × 분리 켬·끔 × 축척 있음·없음, separate_objects 와 analyze_image)의 결과가
    바탕 커밋 3bf6b07 의 지문과 부분마다 같습니다. 새 키는 빼고 견주고(thin_scenes.py), 새 키의 값은 따로 봅니다."""
    with open(BASE_JSON, encoding="utf-8") as f:
        base = json.load(f)
    assert base["commit"] == "3bf6b07" and len(base["cases"]) == 100
    seen = []
    wrong = []
    for key, run in T.cases(ROOT):
        res = run()
        _check_new_keys_at_zero(res)
        got = T.fingerprint(res)
        want = base["cases"].get(key)
        if want != got:
            wrong.append((key, [p for p in T.PARTS if want is None or want.get(p) != got.get(p)]))
        seen.append(key)
    assert sorted(seen) == sorted(base["cases"])
    assert wrong == []


def _subset_cases(extra):
    for key, run in T.cases(ROOT, extra):
        if "사방 띠" in key and "분리 켬" in key:
            continue                                      # 한 번에 3초쯤 걸리는 조합은 (다) 에서만 봅니다
        if key.startswith("rgb|"):
            continue                                      # 자동 임계값 장면은 (다) 에서 봅니다
        yield key, run


def test_세기_0_을_적어_주어도_설정_없음과_같다():
    """(가) thin_iterations=0 을 'rect'·'disk' 로 적어 주어도 설정이 없을 때와 결과(새 키를 뺀 지문)가 같습니다."""
    plain = {key: T.fingerprint(run()) for key, run in _subset_cases(None)}
    assert len(plain) == 22
    for kernel in ("rect", "disk"):
        for key, run in _subset_cases({"thin_iterations": 0, "thin_kernel": kernel}):
            res = run()
            _check_new_keys_at_zero(res, kernel)
            assert T.fingerprint(res) == plain[key], (kernel, key)


def test_세기_0_이면_까락_제거를_부르지_않는다(monkeypatch):
    """(나) 까락 제거 함수가 예외를 내게 바꿔도 세기 0 분석은 끝납니다(부르지 않음). 세기 1 이면 그 예외가 납니다."""
    class Called(Exception):
        pass

    def boom(*args, **kwargs):
        raise Called()

    monkeypatch.setattr(pipeline, "_remove_thin_by_piece", boom)
    monkeypatch.setattr(pipeline, "remove_thin_parts", boom)
    mask = paddy()
    rgb = T.to_rgb(mask)
    for recipe in ("종자", "잎", "줄기 단면"):
        for settings in (None, {"thin_iterations": 0}, thin(0, "rect"), thin(0, "disk", split=True)):
            assert separate_objects(mask, recipe, settings, mm_per_px=T.S600)["n_objects"] > 0
        assert len(analyze_image(rgb, auto=True, recipe=recipe, settings={"thin_iterations": 0})["rows"]) > 0
    with pytest.raises(Called):
        separate_objects(mask, "종자", {"thin_iterations": 1})
    with pytest.raises(Called):
        analyze_image(rgb, auto=True, settings={"thin_iterations": 1})


# ---------------------------------------------------------------------------
# 조각마다 F(c) 로 연 결과 = 영상 전체로 계산한 정의
# ---------------------------------------------------------------------------

def reference_thin(mask, n, kernel):
    """정의를 그대로 영상 전체로 계산합니다: 8-연결 조각 c 마다 c ∩ 열기(fill_holes(c)), 영상 밖은 배경(N + 1 줄 덧댐)."""
    lab, k = ndimage.label(mask, structure=S8)
    out = np.zeros(mask.shape, dtype=bool)
    p = n + 1
    for i in range(1, k + 1):
        c = lab == i
        f = ndimage.binary_fill_holes(c)                       # 기본 구조(십자) = 4-연결 구멍
        g = remove_thin_parts(np.pad(f, p), n, kernel)[p:-p, p:-p]
        out |= c & g
    return out, k


def random_mask(rng):
    h, w = int(rng.integers(40, 130)), int(rng.integers(40, 130))
    noise = ndimage.gaussian_filter(rng.random((h, w)), sigma=float(rng.uniform(1.2, 4.0)))
    m = noise > np.quantile(noise, float(rng.uniform(0.35, 0.75)))
    canvas = m.astype(np.uint8)
    for _ in range(int(rng.integers(0, 6))):                   # 가는 선(테두리에 닿는 것 포함)
        p0 = (int(rng.integers(-5, w + 5)), int(rng.integers(-5, h + 5)))
        p1 = (int(rng.integers(-5, w + 5)), int(rng.integers(-5, h + 5)))
        cv2.line(canvas, p0, p1, 1, int(rng.integers(1, 5)))
    for _ in range(int(rng.integers(0, 3))):                   # 고리와 그 안의 작은 조각(다른 조각의 구멍 안 조각)
        cx, cy, r = int(rng.integers(0, w)), int(rng.integers(0, h)), int(rng.integers(6, 25))
        cv2.circle(canvas, (cx, cy), r, 1, int(rng.integers(1, 6)))
        cv2.circle(canvas, (cx, cy), max(1, r // 4), 1, -1)
    m = canvas.astype(bool)
    for _ in range(int(rng.integers(0, 8))):                   # 반사광 구멍
        cx, cy = int(rng.integers(0, w)), int(rng.integers(0, h))
        m[max(cy - 2, 0):cy + 2, max(cx - 2, 0):cx + 2] = False
    return m


@pytest.mark.parametrize("kernel", ["rect", "disk"])
def test_조각마다_연_결과는_영상_전체로_계산한_정의와_같다(kernel):
    rng = np.random.default_rng(20261210 + len(kernel))
    checked = border_pieces = 0
    for _ in range(45):
        m = random_mask(rng)
        before = m.copy()
        for n in (1, 2, 3, 5, 8):
            got, info = pipeline._remove_thin_by_piece(m, n, kernel)
            want, k = reference_thin(m, n, kernel)
            assert got.dtype == bool and np.array_equal(got, want), (kernel, n)
            assert info["removed_px"] == int(m.sum()) - int(want.sum())
            lab, _ = ndimage.label(m, structure=S8)
            gone = sum(1 for i in range(1, k + 1) if not want[lab == i].any())
            assert info["removed_pieces"] == gone
            checked += 1
        assert np.array_equal(m, before)                       # 입력을 바꾸지 않습니다
        border_pieces += int(m[0].any() or m[-1].any() or m[:, 0].any() or m[:, -1].any())
    assert checked == 225 and border_pieces > 30


def test_separate_objects_는_입력_마스크를_바꾸지_않는다():
    m = paddy().copy()
    before = m.copy()
    for kernel in ("rect", "disk"):
        separate_objects(m, "잎", thin(4, kernel))
    assert np.array_equal(m, before)


def test_지운_픽셀과_사라진_조각_수():
    """줄기 단면 레시피(메우기·가장자리 제외 끔)에 최소 면적 0 이면 라벨의 물체 픽셀 = 까락 제거 뒤 마스크입니다.
    정조 장면의 셋째 줄(까락으로 이어진 쌍, 겹친 쌍, 세 알 묶음, 잡티, 고리, 둥근 낟알)과 그 위아래 낟알 일부."""
    m = np.ascontiguousarray(paddy()[540:960])
    for kernel in ("rect", "disk"):
        for n in (1, 4, 15):
            res = separate_objects(m, "줄기 단면", thin(n, kernel, min_area_px=0))
            want, k = reference_thin(m, n, kernel)
            assert np.array_equal(res["labels"] > 0, want)
            assert res["counts"]["thin_removed_px"] == int(m.sum()) - int(want.sum())
            lab, _ = ndimage.label(m, structure=S8)
            gone = sum(1 for i in range(1, k + 1) if not want[lab == i].any())
            assert res["counts"]["thin_removed_pieces"] == gone > 0
            assert res["counts"]["specks_removed"] == 0
            assert list(res["counts"])[-2:] == list(T.NEW_COUNT_KEYS)


def test_다_지워지면_물체_0개이고_지운_수를_남긴다():
    m = np.zeros((60, 80), dtype=bool)
    m[10:13, 5:70] = True                       # 폭 3 의 선
    m[30:34, 5:70] = True                       # 폭 4 의 선
    m[45:47, 10:12] = True                      # 작은 점
    res = separate_objects(m, "잎", thin(2))
    assert res["n_objects"] == 0 and not res["labels"].any()
    assert res["counts"]["thin_removed_px"] == int(m.sum()) and res["counts"]["thin_removed_pieces"] == 3
    assert res["conditions"]["thin_removed_width_px"] == 5 and res["conditions"]["order"][0] == THIN_ORDER_DESCRIPTION
    # 까락 제거 뒤 남은 조각이 모두 최소 면적보다 작을 때(잡티만 남음)도 지운 수를 남깁니다.
    m2 = m.copy()
    m2[50:57, 60:67] = True                     # 7 × 7 = 49 px < 50 px
    res = separate_objects(m2, "종자", thin(2, "rect"))           # 정사각형 요소는 7 × 7 정사각형을 그대로 둡니다
    assert res["n_objects"] == 0
    assert res["counts"]["specks_removed"] == 1 and res["counts"]["speck_px"] == 49
    assert res["counts"]["thin_removed_px"] == int(m.sum()) and res["counts"]["thin_removed_pieces"] == 3


# ---------------------------------------------------------------------------
# 까락·지경이 지워져 길이가 까락 없는 낟알에 가까워짐
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("kernel", ["rect", "disk"])
def test_까락과_지경이_지워져_길이가_까락_없는_낟알에_가까워진다(kernel):
    """추가 명세 8장의 까락 낟알(까락 폭 3, 지경 토막 폭 7)을 12방향으로 놓고 종자 레시피로 처리합니다."""
    shape = (420, 420)
    for ang in range(0, 180, 15):
        awned = T.awned(shape, 210.2, 209.7, 86, 39, ang)
        body = T.lens(shape, 210.2, 209.7, 86, 39, ang)
        r0 = separate_objects(awned, "종자")
        r4 = separate_objects(awned, "종자", thin(4, kernel))
        b0 = separate_objects(body, "종자")
        b4 = separate_objects(body, "종자", thin(4, kernel))
        assert r4["n_objects"] == 1 and r4["counts"]["specks_removed"] == 0          # 토막이 남지 않습니다
        # 영상 테두리에서 떨어진 혼자 놓인 낟알은 공개 함수 remove_thin_parts 의 결과와 픽셀까지 같습니다.
        assert np.array_equal(r4["labels"] > 0, remove_thin_parts(awned, 4, kernel))
        sg = {name: measure_objects_sg(None, labels=r["labels"])[0] for name, r in
              (("a0", r0), ("a4", r4), ("b0", b0), ("b4", b4))}
        ij = {name: measure_labels(r["labels"])[0] for name, r in (("a0", r0), ("a4", r4), ("b0", b0), ("b4", b4))}
        assert sg["a0"]["SG_L"] - sg["b0"]["SG_L"] > 60 and ij["a0"]["Feret"] - ij["b0"]["Feret"] > 60
        assert abs(sg["a4"]["SG_L"] - sg["b4"]["SG_L"]) < 2.0 and abs(sg["a4"]["SG_W"] - sg["b4"]["SG_W"]) < 1.0
        assert abs(ij["a4"]["Feret"] - ij["b4"]["Feret"]) < 2.0
        assert abs(ij["a4"]["MinFeret"] - ij["b4"]["MinFeret"]) < 1.0
        # 까락 없는 낟알(세기 0)과의 차이: 끝이 조금 깎일 뿐입니다(이 도형에서 rect 2.1~9.8 px, disk 2.9~5.9 px).
        assert abs(sg["a4"]["SG_L"] - sg["b0"]["SG_L"]) < 10.5 and abs(ij["a4"]["Feret"] - ij["b0"]["Feret"]) < 10.5


def test_까락으로만_이어진_두_알은_갈리고_분리_표시는_붙지_않는다():
    """추천 12: 까락 제거로 갈린 낟알에는 'split' 표시를 붙이지 않습니다."""
    shape = (300, 480)
    m = T.awned(shape, 120.3, 150.2, 70, 30, 0, awn_len=80.0) | T.lens(shape, 334.6, 150.2, 70, 30, 0)
    assert separate_objects(m, "종자")["n_objects"] == 1
    res = separate_objects(m, "종자", thin(4))
    assert res["n_objects"] == 2
    assert [o["flags"] for o in res["objects"]] == [[], []] and [o["n_parts"] for o in res["objects"]] == [1, 1]
    assert res["counts"]["n_parents"] == 2 and res["counts"]["split_line_px"] == 0


# ---------------------------------------------------------------------------
# 반사광 구멍(구멍은 구멍으로 남고, 얇은 벽이 뚫리지 않음)
# ---------------------------------------------------------------------------

def _hole_grain(ang, wall, opened_with=None):
    """까락 없는 타원 낟알(반장축 70, 반단축 32)의 옆구리 가장자리에서 wall px 안쪽에 반지름 5 의 반사광 구멍.

    opened_with=(N, kernel) 이면 낟알 모양을 먼저 그 요소로 연 모양으로 둡니다(그 요소로 열어도 바뀌지 않는 낟알)."""
    shape = (240, 240)
    cx, cy, a, b = 120.3, 119.6, 70, 32
    grain = T.ellipse(shape, cx, cy, a, b, ang)
    if opened_with is not None:
        grain = remove_thin_parts(grain, *opened_with)
    th = math.radians(ang)
    off = b - wall - 5
    hole = T.disc(shape, cx - off * math.sin(th), cy + off * math.cos(th), 5.0)
    return grain, grain & ~hole


@pytest.mark.parametrize("kernel", ["disk", "rect"])
def test_가장자리_가까운_반사광_구멍이_있는_낟알의_넓이는_세기_0_과_같다(kernel):
    """벽 두께 3~8 px. 낟알 모양이 그 요소로 열어도 그대로인 낟알이면 결과(라벨·Area)가 세기 0 과 같습니다."""
    for n in (2, 4, 6):
        for ang in range(0, 180, 30):
            for wall in range(3, 9):
                _, m = _hole_grain(ang, wall, opened_with=(n, kernel))
                r0 = separate_objects(m, "종자")
                rn = separate_objects(m, "종자", thin(n, kernel))
                assert rn["n_objects"] == r0["n_objects"] == 1
                assert np.array_equal(rn["labels"], r0["labels"]), (n, ang, wall)
                assert measure_labels(rn["labels"])[0]["Area"] == measure_labels(r0["labels"])[0]["Area"]
                assert rn["counts"]["holes_filled"] == r0["counts"]["holes_filled"] == 1


@pytest.mark.parametrize("kernel", ["disk", "rect"])
def test_반사광_구멍이_벽을_뚫지_않는다(kernel):
    """그냥 그린 타원 낟알: 세기 4 에서 구멍 난 낟알의 Area 는 같은 낟알(구멍 없음)을 같은 세기로 처리한 Area 와 같습니다.
    구멍을 메우지 않은 마스크를 그대로 열면(F(c) 없이) 얇은 벽이 지워져 구멍이 바깥과 이어지고 Area 가 줄어듭니다."""
    for ang in range(0, 180, 30):
        for wall in range(3, 9):
            grain, m = _hole_grain(ang, wall)
            a_hole = measure_labels(separate_objects(m, "종자", thin(4, kernel))["labels"])[0]["Area"]
            a_grain = measure_labels(separate_objects(grain, "종자", thin(4, kernel))["labels"])[0]["Area"]
            assert a_hole == a_grain, (ang, wall)
            a0 = measure_labels(separate_objects(m, "종자")["labels"])[0]["Area"]
            assert 0 <= a0 - a_hole <= 0.01 * a0                 # 세기 0 과는 끝이 조금 깎인 만큼만 다릅니다
            if wall <= 4:
                naive = separate_objects(remove_thin_parts(m, 4, kernel), "종자")["labels"]
                assert measure_labels(naive)[0]["Area"] < a_hole - 50


# ---------------------------------------------------------------------------
# 사방 띠(G-01)
# ---------------------------------------------------------------------------

def _clean_band_scenes():
    """정조 장면에서 왼쪽 테두리에 닿은 낟알 묶음(D)을 뺀 장면과, 거기에 네 변 폭 12 px 의 띠를 더한 장면."""
    m = paddy()
    lab, _ = ndimage.label(m, structure=S8)
    d = np.unique(lab[1050, 0:200])
    clean = m & ~np.isin(lab, d[d > 0])
    band = clean.copy()
    band[:12] = band[-12:] = True
    band[:, :12] = band[:, -12:] = True
    return clean, band


def test_사방_띠_장면에서_물체가_그대로다():
    """G-01: 띠(영상 네 변에 닿은 고리)는 F 가 영상 전체라 지워지지 않고, 띠 안의 낟알은 띠가 없을 때와 라벨까지 같습니다."""
    clean, band = _clean_band_scenes()
    combos = [(n, k, False) for n in (0, 2, 4, 6, 15) for k in ("rect", "disk")] + [(4, "disk", True)]
    for n, kernel, split in combos:
        a = separate_objects(clean, "종자", thin(n, kernel, split=split), mm_per_px=T.S600)
        b = separate_objects(band, "종자", thin(n, kernel, split=split), mm_per_px=T.S600)
        assert b["n_objects"] == a["n_objects"] >= 18, (n, kernel, split)
        assert np.array_equal(a["labels"], b["labels"]), (n, kernel, split)
        assert b["counts"]["excluded_edge"] >= 1                 # 띠는 가장자리 물체로 빠집니다
        # 띠에서 지워진 픽셀은 원판 요소가 둥글게 깎은 영상의 네 모서리뿐입니다(정사각형 요소는 0).
        extra = b["counts"]["thin_removed_px"] - a["counts"]["thin_removed_px"]
        assert extra == 0 if (kernel == "rect" or n == 0) else 0 < extra <= 4 * (n + 1) ** 2


def test_띠에_닿은_낟알이_있는_사방_띠_장면():
    """띠에 닿은 낟알은 띠와 한 조각이라 그 F 가 영상 전체가 되어 깎이지 않습니다. 분리를 끈 원형 요소(기본값)에서는
    물체 수가 띠가 없을 때와 같습니다(분리를 켜거나 정사각형 요소로 세기 6 이상이면 다를 수 있음. 모듈 설명)."""
    m = paddy()
    band = T.paddy_scene(with_band=True)[0]
    for n in (0, 2, 4, 6, 15):
        a = separate_objects(m, "종자", thin(n), mm_per_px=T.S600)
        b = separate_objects(band, "종자", thin(n), mm_per_px=T.S600)
        assert b["n_objects"] == a["n_objects"] > 0


# ---------------------------------------------------------------------------
# 영상 가장자리(영상 밖은 배경)
# ---------------------------------------------------------------------------

def _edge_scene():
    """P: 까락만 위 테두리에 닿은 낟알(까락이 테두리로 올라간 뒤 테두리를 따라 100 px 누움, 폭 3).
    Q: 몸통이 오른쪽 테두리에서 잘린 낟알. R: 안쪽 낟알."""
    shape = (300, 400)
    m = T.lens(shape, 120.2, 110.3, 60, 26, 90)
    m[0:56, 119:122] = True
    m[0:3, 119:220] = True
    m |= T.ellipse(shape, 385.4, 150.2, 50, 25, 0)
    m |= T.ellipse(shape, 250.3, 220.6, 50, 25, 0)
    return m


@pytest.mark.parametrize("kernel", ["rect", "disk"])
def test_까락만_테두리에_닿은_낟알은_재고_몸통이_잘린_낟알은_뺀다(kernel):
    m = _edge_scene()
    r0 = separate_objects(m, "종자")
    assert r0["n_objects"] == 1 and [e["reason"] for e in r0["excluded"]] == ["edge", "edge"]
    for n in (2, 4):
        res = separate_objects(m, "종자", thin(n, kernel))
        rows = measure_labels(res["labels"])
        assert res["n_objects"] == 2
        xs = sorted(r["X"] for r in rows)                                    # P 와 R 을 잽니다
        assert abs(xs[0] - 120.7) < 1.0 and abs(xs[1] - 250.8) < 1.0
        assert [e["reason"] for e in res["excluded"]] == ["edge"]            # Q 만 빠집니다
        assert res["excluded"][0]["bbox"][0] + res["excluded"][0]["bbox"][2] == 400
        assert "edge" not in res["objects"][0]["flags"]
        # 가장자리 제외를 끈 잎 레시피에서도 테두리를 따라 누운 까락이 남지 않습니다(영상 밖을 배경으로 봄).
        leaf = separate_objects(m, "잎", thin(n, kernel))
        assert not (leaf["labels"][0:3, 100:240] > 0).any()
    # 공개 함수(추가 명세 7장 그대로)는 영상 밖을 물체로 보아 세기 2 에서 테두리를 따라 누운 까락이 남습니다.
    assert remove_thin_parts(m, 2, kernel)[0:3, 130:215].any()


# ---------------------------------------------------------------------------
# 분석 조건: 세기, 모양, 사라지는 폭
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("dpi", [300, 600, 1200])
def test_사라지는_폭을_px_와_mm_로_남긴다(dpi):
    s = 25.4 / dpi
    mask = paddy()[:300, :600]
    for n in (1, 4, 15):
        for kernel in ("rect", "disk"):
            cond = separate_objects(mask, "종자", thin(n, kernel), mm_per_px=s)["conditions"]
            assert (cond["thin_iterations"], cond["thin_kernel"]) == (n, kernel)
            assert cond["thin_removed_width_px"] == 2 * n + 1
            assert cond["thin_removed_width_mm"] == (2 * n + 1) * s
            assert cond["order"] == [THIN_ORDER_DESCRIPTION] + ORDER_DESCRIPTION
            assert json.loads(json.dumps(cond)) == cond
    cond = separate_objects(mask, "종자", thin(4), mm_per_px=None)["conditions"]
    assert cond["thin_removed_width_px"] == 9 and cond["thin_removed_width_mm"] is None
    assert round(separate_objects(mask, "종자", thin(4), mm_per_px=s)["conditions"]["thin_removed_width_mm"], 4) == {
        300: 0.762, 600: 0.381, 1200: 0.1905}[dpi]


def test_analyze_image_의_분석_조건과_수에도_들어간다():
    rgb = T.to_rgb(paddy())
    res = analyze_image(rgb, auto=True, mm_per_px=T.S600, settings=thin(4, "rect"))
    obj = res["conditions"]["objects"]
    assert obj["thin_iterations"] == 4 and obj["thin_kernel"] == "rect"
    assert obj["thin_removed_width_px"] == 9 and obj["thin_removed_width_mm"] == 9 * T.S600
    assert obj["order"][0] == THIN_ORDER_DESCRIPTION
    assert res["counts"]["thin_removed_px"] > 0 and "separate_objects.thin" in res["timings_s"]
    seg = separate_objects(pipeline.segment_auto(rgb)[0], "종자", thin(4, "rect"), mm_per_px=T.S600)
    assert np.array_equal(res["labels"], seg["labels"]) and res["counts"] == seg["counts"]
    assert len(res["rows"]) == seg["n_objects"]


# ---------------------------------------------------------------------------
# 세기 15
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("kernel", ["rect", "disk"])
def test_세기_15(kernel):
    """세기의 위 한계 15(폭 31 px 미만이 사라짐). 16 은 받지 않습니다."""
    m = paddy()
    res = separate_objects(m, "줄기 단면", thin(15, kernel, min_area_px=0), mm_per_px=T.S600)
    assert res["conditions"]["thin_removed_width_px"] == 31
    assert res["conditions"]["thin_removed_width_mm"] == 31 * T.S600
    got = res["labels"] > 0
    assert not (got & ~m).any()                                  # 원래 없던 픽셀은 생기지 않습니다
    assert np.array_equal(got, reference_thin(m, 15, kernel)[0])
    lab, n = ndimage.label(m, structure=S8)
    # 폭 31 px 이 안 되는 잡티와 고리 안의 작은 낟알(폭 24)은 사라지고, 큰 낟알과 고리(F 가 원판이라)는 남습니다.
    centre = lab[750, 1350]                                       # 고리 안의 작은 낟알(칸 (4, 2)의 가운데)
    assert centre > 0 and not got[lab == centre].any()
    ring = lab[750, 1350 + 50]
    assert ring > 0 and ring != centre and got[lab == ring].sum() >= 0.95 * (lab == ring).sum()
    assert res["n_objects"] >= 18 and res["counts"]["thin_removed_pieces"] >= 13
    with pytest.raises(ValueError, match="thin_iterations"):
        separate_objects(m, "줄기 단면", thin(16, kernel))
