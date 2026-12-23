"""Phase 11 재수정 5차 시험(합성 장면만). 한 커밋에 한 단계씩 쌓습니다(docs/DECISIONS.md '재수정 5차').

C1(결과가 재수정 3.2 와 같은 고침):
- 메모리: 다시 찾기 단계의 연결 성분 계산이 잡음 조각(큰 사진에서 수백만 개)까지 세어 최대 메모리가 커졌습니다. 줄 묶음마다
  속(경계에서 3 px 넘게 안쪽)을 가질 수 없는 작은 조각(_SUGGEST_MIN_INNER_AREA 미만)을 지운 뒤 셉니다. 점·결과는 같습니다.
- 규칙 글(SUGGEST_DEFINITION)의 서식 인자 차례: 인자 하나가 밀려 'ΔE T × 3.0'·'무리는 후보 0개 이상'으로 찍혔습니다.
- lost 권고(R1132-N3): '색이 다른 낟알마다 점을 하나씩'을 넣습니다.

C2(독립 재확인 R1132-N1): 3.2 의 '붙었으나 한 물체 안이 아님(outside)' 규칙이 그림자만이 아니라 3 px 안으로 나란히 놓인
다른 색 품종 낟알(현미·흑미, 현미·적미 쌍)도 주의 없이 뺐습니다. 붙었으나 한 물체 안이 아닌 무리는
(ㄷ) 무리 색이 가장 가까운 배경색과 같은 색조·채도에 더 어두우면(a*b* 차 < T × SUGGEST_SIMILAR_FRACTION) 그림자로 보아 그대로
    빼고,
(ㄹ) 아니면서 홀로도 낟알답고 크기를 견줄 만하고 닿은 후보의 과반이 몸통을 감싸지 않으면(초승달 꼴이 아님) 독립 낟알
    무리로 다룹니다. 그 밖은 3.2 처럼 뺍니다. 새 수는 없습니다.

C3(독립 재확인 R1132-N1·R114-N2): 한쪽 끝이 짙은 낟알의 끝도 '붙었으나 한 물체 안이 아님'으로 빠져 낟알이 몸통만큼만
재였습니다. 그림자 색이 아니고 무리 후보의 과반이 몸통의 다른 색 끝이면(몸통을 감싸지 않고, 합친 꼴이 몸통보다 충실하고,
후보 픽셀의 과반이 몸통 긴 축 투영 범위 밖) 덧붙임 판정으로 넘깁니다. 4차 판(6b2ec1f)은 긴 축·감쌈 조건 없이 끝을 보아
흰 바탕의 푸른 그림자를 '낟알 2' 로 쟀습니다(R114-N2). 새 수는 없습니다.
"""

import math

import cv2
import numpy as np
import pytest

from plantimg import segment
from plantimg.pipeline import analyze_image
from plantimg.segment import sample_color, suggest_samples
from tests.unit import suggest_scenes as S


# ---------------------------------------------------------------------------
# C1: 규칙 글과 권고 글
# ---------------------------------------------------------------------------

def test_규칙_글은_닮은_후보의_몫과_무리_최소_후보_수를_제_값으로_적는다():
    d = segment.SUGGEST_DEFINITION
    assert "ΔE T × %.1f 미만인 후보를 한 무리로" % segment.SUGGEST_SIMILAR_FRACTION in d
    assert "무리는 후보 %d개 이상" % segment.SUGGEST_MIN_CANDIDATES in d
    assert "최대 %d개). 무리의 낟알다움" % segment.SUGGEST_MAX_GRAIN_COLORS in d
    assert "후보가 %d개 미만이면 실패" % segment.SUGGEST_MIN_CANDIDATES in d
    assert "(9) 낟알 점이 %d개보다 적으면" % segment.SUGGEST_MAX_GRAIN_COLORS in d
    # 예전에 밀려 찍히던 값
    assert "ΔE T × 3.0" not in d and "후보 0개 이상" not in d


def test_빠지는_무리_권고는_색이_다른_낟알마다_점을_하나씩_찍으라고_한다():
    from plantimg.app import session

    advice = session.SUGGEST_LOST_ADVICE
    assert "색이 다른 낟알이 여럿이면 색이 다른 낟알마다 점을 하나씩 찍어 주십시오." in advice
    # 앞 판의 권고(한 점 더, 막대 위 점 지우기, 낟알이 아니면 그대로)는 그대로 남습니다
    assert advice.startswith("이 물체가 낟알이면 그 위에 '낟알' 표본을 한 점 더 찍어 주십시오.")
    assert "낟알 아닌 물체(라벨 막대·글자 등) 위에 있으면 그 점은 지워 주십시오." in advice
    assert advice.endswith("낟알이 아니면 그대로 두십시오.")


# ---------------------------------------------------------------------------
# C1: 메모리(다시 찾기의 연결 성분. 순수 최적화라 점·결과가 같음)
# ---------------------------------------------------------------------------

def _full_components(binary):
    return segment._components(binary, 8)


@pytest.mark.parametrize("chunk_rows", [None, 37, 128])
def test_작은_조각을_지운_연결_성분은_속을_가질_수_있는_성분을_같은_차례로_모두_남긴다(chunk_rows):
    rng = np.random.default_rng(4)
    h, w = 1100, 700
    binary = rng.random((h, w)) < 0.18                 # 작은 잡음 조각이 많음
    yy, xx = np.mgrid[0:h, 0:w]
    for _ in range(60):                                 # 띠 경계를 가로지를 만한 큰 덩어리·가는 막대
        cy, cx, r = rng.integers(0, h), rng.integers(0, w), rng.integers(4, 40)
        binary |= (yy - cy) ** 2 + (xx - cx) ** 2 <= r * r
    binary[300:302, 50:650] = True
    count, labels, stats = _full_components(binary)
    count2, labels2, stats2 = segment._suggest_object_components(binary.copy(), chunk_rows=chunk_rows)
    assert count2 < count // 4, (count, count2)
    # 지운 픽셀은 모두 넓이가 기준 미만인 성분의 것입니다
    removed = binary & (labels2 == 0)
    assert removed.any() and (stats[labels[removed], 4] < segment._SUGGEST_MIN_INNER_AREA).all()
    keep = np.flatnonzero(stats[:, 4] >= segment._SUGGEST_MIN_INNER_AREA)
    keep = keep[keep > 0]
    keep2 = np.flatnonzero(stats2[:, 4] >= segment._SUGGEST_MIN_INNER_AREA)
    keep2 = keep2[keep2 > 0]
    # 넓이가 기준 이상인 성분은 같은 차례로 같은 통계·같은 픽셀입니다
    assert np.array_equal(stats[keep], stats2[keep2])
    for k, k2 in zip(keep[:40], keep2[:40]):
        assert np.array_equal(labels == k, labels2 == k2)


@pytest.mark.parametrize("make", [lambda: S.gray_margin(30), lambda: S.gray_margin_mixed(),
                                  lambda: S.white_scan_bars(10, 20), lambda: S.gray_margin_two_shapes()])
def test_다시_찾기의_성분을_작은_조각을_지우고_세어도_제안이_바이트까지_같다(make, monkeypatch):
    rgb = make()["rgb"]
    seen = []
    orig = segment._suggest_object_components

    def spy(binary, chunk_rows=None):
        n_full = int(_full_components(binary)[0])
        out = orig(binary, chunk_rows=chunk_rows)
        seen.append((n_full, int(out[0])))
        return out

    monkeypatch.setattr(segment, "_suggest_object_components", spy)
    r = suggest_samples(rgb)
    assert seen and all(n2 <= n for n, n2 in seen), seen
    monkeypatch.setattr(segment, "_suggest_object_components", lambda binary, chunk_rows=None: _full_components(binary))
    ref = suggest_samples(rgb)
    assert repr(r) == repr(ref)


# ---------------------------------------------------------------------------
# 단계 2(독립 재확인 R1132-N1): 붙었으나 한 물체 안이 아닌 무리 가운데 그림자가 아닌 것
# ---------------------------------------------------------------------------
DPI = 200
MM = 25.4 / DPI


def _grain_points(r):
    return [p for p in r["points"] if p["category"] == "낟알"]


def _on(scene, r):
    """낟알 점마다 'g'(낟알 위) / 'o'(낟알 아닌 물체 위) / 'b'(배경 위)."""
    return "".join("g" if scene["grains"][p["y"], p["x"]] else ("o" if scene["others"][p["y"], p["x"]] else "b")
                   for p in _grain_points(r))


def _measure_samples(scene, bg, gr):
    """주어진 표본색으로 표본색 분석: (물체 수, 그린 낟알 가운데 한 물체와 IoU ≥ 0.9 인 낟알 수, 픽셀 90 % 이상이 물체 안인
    낟알 수)."""
    res = analyze_image(scene["rgb"], samples={"배경": bg, "낟알": gr}, recipe="종자", mm_per_px=MM, with_color=False)
    lab = res["labels"]
    good = inside = 0
    for g in range(1, scene["n_grains"] + 1):
        m = scene["grains"] == g
        inside += float(np.count_nonzero(lab[m])) >= 0.9 * float(np.count_nonzero(m))
        v, c = np.unique(lab[m], return_counts=True)
        j = int(np.argmax(c))
        if v[j]:
            o = lab == v[j]
            good += float((o & m).sum()) >= 0.9 * float((o | m).sum())
    return len(res["rows"]), good, inside


def _measure(scene, r):
    bg = [tuple(p["rgb"]) for p in r["points"] if p["category"] == "배경"]
    return _measure_samples(scene, bg, [tuple(p["rgb"]) for p in _grain_points(r)])


def _deepest(mask):
    pad = np.pad(mask.astype(np.uint8), 1)
    d = cv2.distanceTransform(pad, cv2.DIST_L2, cv2.DIST_MASK_PRECISE)[1:-1, 1:-1]
    y, x = divmod(int(np.argmax(d)), mask.shape[1])
    return int(x), int(y)


def _oracle(scene, grain_ids, backgrounds=(S.GRAY_PAPER, S.MARGIN)):
    """정답 표본: 배경색(회색 종이·흰 여백)마다 그 영역의 가장 깊은 곳 하나씩과 grain_ids 낟알(색마다 하나)의 가장 깊은 곳."""
    rgb = scene["rgb"]
    free = (scene["grains"] == 0) & ~scene["others"]
    bg = []
    for color in backgrounds:
        m = free & np.all(np.abs(rgb.astype(np.int16) - np.asarray(color, np.int16)) < 20, axis=2)
        bg.append(tuple(int(v) for v in sample_color(rgb, *_deepest(m), diameter=9)))
    gr = [tuple(int(v) for v in sample_color(rgb, *_deepest(scene["grains"] == g), diameter=9)) for g in grain_ids]
    return bg, gr


PAIRS = {"현미·흑미 쌍 3 px": lambda: S.gray_margin_near_pairs(30, 3),
         "현미·적미 쌍 3 px": lambda: S.gray_margin_near_pairs(30, 3, S.RED_RICE)}


@pytest.mark.parametrize("name", list(PAIRS))
def test_나란히_붙은_다른_색_품종_낟알은_독립_낟알_무리로_보아_두_색_모두_잰다(name):
    """1be8879 는 3 px 안으로 나란히 놓인 다른 색 낟알 무리를 '붙었으나 한 물체 안이 아님'(outside)으로 빼, 흑미·적미 30알이
    배경으로 빠지거나 덜 재였습니다(주의 없음)."""
    scene = PAIRS[name]()
    r = suggest_samples(scene["rgb"])
    assert r["ok"], (name, r["reason_code"])
    assert set(_on(scene, r)) == {"g"} and len(_grain_points(r)) >= 2, (name, r["points"], r["dropped"])
    assert all(d["why"] != "outside" for d in r["dropped"]), r["dropped"]
    b_ids = set(scene["b_ids"])
    on_ids = [int(scene["grains"][p["y"], p["x"]]) for p in _grain_points(r)]
    assert any(g in b_ids for g in on_ids) and any(g not in b_ids for g in on_ids), on_ids
    # 모든 낟알이 물체 안입니다. 3 px 사이는 정답 표본으로도 몇 쌍이 한 물체가 되므로(흐림) 물체 수는 정답 표본과 견줍니다
    n, good, inside = _measure(scene, r)
    assert inside == 60, (name, n, good, inside)
    if name == "현미·흑미 쌍 3 px":
        first_a = min(g for g in range(1, 61) if g not in b_ids)
        assert (n, good) == _measure_samples(scene, *_oracle(scene, [first_a, min(b_ids)]))[:2]


SHADOWS = {"흰 바탕 옅은 그림자 8 px": lambda: S.white_shadowed(),
           "흰 바탕 옅은 그림자 12 px": lambda: S.white_shadowed(d=12),
           "회색 종이 짙은 그림자 8 px": lambda: S.gray_shadowed()}


@pytest.mark.parametrize("name", list(SHADOWS))
def test_그림자는_계속_낟알_밖에_붙음으로_빼고_알리지_않는다(name):
    """지킴: 그림자 무리 색은 가장 가까운 배경색과 a*b* 차가 작고 더 어둡습니다(같은 색조·채도)."""
    scene = SHADOWS[name]()
    r = suggest_samples(scene["rgb"])
    assert r["ok"] and set(_on(scene, r)) == {"g"} and len(_grain_points(r)) == 1, (name, r["points"])
    assert any(d["why"] == "outside" for d in r["dropped"]), r["dropped"]
    assert r["lost"] == []
    n, good, _ = _measure(scene, r)
    assert (n, good) == (40, 40), name


def test_그림자_색_판정은_가장_가까운_배경색과_색조_채도가_같고_더_어두운_색():
    t = 15.0
    assert segment._suggest_shadow_like(S.SHADE_GRAY, [S.GRAY_PAPER, S.MARGIN], t)
    assert segment._suggest_shadow_like(S.SHADE_LIGHT, [S.GRAY_PAPER, S.MARGIN], t)
    # 흑미는 회색 종이보다 어둡지만 붉은 보라빛이라(a*b* 차 약 9.8) 그림자가 아님
    assert not segment._suggest_shadow_like(S.BLACK_RICE, [S.GRAY_PAPER, S.MARGIN], t)
    # 짙은 낟알 끝(갈색)·밝은 회색(더 밝음)은 그림자가 아님
    assert not segment._suggest_shadow_like(S.DARK_TIP, [S.GRAY_PAPER, S.MARGIN], t)
    assert not segment._suggest_shadow_like((90, 99, 104), [S.GRAY_PAPER, S.MARGIN], t)


def _ellipse(shape, center, axes, ang):
    m = np.zeros(shape, np.uint8)
    cv2.ellipse(m, (int(round(center[0])), int(round(center[1]))), axes, float(ang), 0, 360, 1, -1)
    return m.astype(bool)


def _as_candidate(mask):
    ys, xs = np.nonzero(mask)
    y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    crop = mask[y0:y1, x0:x1].copy()
    return {"box": (int(x0), int(y0), int(x1 - x0), int(y1 - y0)), "filled": crop, "own": crop}


def test_몸통을_감싸는_꼴은_그림자이고_볼록한_낟알과_끝은_감싸지_않는다():
    """색조가 배경과 조금 달라 그림자 색 판정을 넘는 그림자(흰 바탕의 누런·푸른 그림자)도 낟알 몸통을 따라 휜 초승달 꼴이라
    독립 낟알 무리가 아닙니다. 감쌈 = 후보 꼴의 볼록 껍질 안에서 꼴로부터 3 px 넘게 떨어진 픽셀의 과반이 몸통."""
    shape = (220, 220)
    for ang in range(0, 180, 15):
        body = _ellipse(shape, (100, 100), (27, 12), ang)
        for d in (3, 5, 8, 12):
            shadow = _ellipse(shape, (100 + d, 100 + d), (27, 12), ang) & ~body
            assert segment._suggest_attached(body, body, [_as_candidate(shadow)], [0], shape=True)[:3] == (1, 0, 1), (ang, d)
        # 3 px 사이로 나란히 놓인 다른 낟알
        th = math.radians(ang + 90)
        pair = _ellipse(shape, (100 + 27 * math.cos(th), 100 + 27 * math.sin(th)), (27, 12), ang)
        assert not (pair & body).any()
        assert segment._suggest_attached(body, body, [_as_candidate(pair)], [0], shape=True)[:3] == (1, 0, 0), ang
        # 장축 한쪽 끝(끝 몫 0.1~0.5)
        ys, xs = np.nonzero(body)
        u = (xs - 100) * math.cos(math.radians(ang)) + (ys - 100) * math.sin(math.radians(ang))
        for frac in (0.1, 0.2, 0.3, 0.4, 0.5):
            tip = np.zeros(shape, bool)
            sel = u > 27 * (1 - 2 * frac)
            tip[ys[sel], xs[sel]] = True
            rest = body & ~tip
            assert segment._suggest_attached(rest, rest, [_as_candidate(tip)], [0], shape=True)[2] == 0, (ang, frac)


# ---------------------------------------------------------------------------
# 단계 3(독립 재확인 R1132-N1·R114-N2): 고른 낟알의 다른 색 끝
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("frac", [0.2, 0.3, 0.4])
def test_끝이_짙은_낟알은_끝까지_한_낟알로_잰다(frac):
    """1be8879 는 낟알 한쪽 끝의 짙은 부분을 '낟알 밖에 붙음'(outside)으로 빼, 낟알을 몸통만큼만 쟀습니다(주의 없음)."""
    scene = S.gray_margin_tipped(30, frac)
    r = suggest_samples(scene["rgb"])
    assert r["ok"] and _on(scene, r) == "gg", (r["points"], r["dropped"])
    assert all(d["why"] != "outside" for d in r["dropped"]), r["dropped"]
    n, good, _ = _measure(scene, r)
    assert (n, good) == (30, 30), (frac, n, good)


def test_끝이_흰_낟알은_점을_더하지_못해도_빠지는_무리_알림을_남긴다():
    """지킴(참 경보): 흰 끝은 흰 여백과 색이 가까워 점을 더하면 해침이 커 더하지 못합니다(낟알이 짧게 재임). 알림은 남습니다."""
    scene = S.gray_margin_tipped(30, 0.4, S.WHITE_TIP)
    r = suggest_samples(scene["rgb"])
    assert r["ok"] and _on(scene, r) == "g"
    assert [lo["n"] for lo in r["lost"]] == [30], r["lost"]


BLUE_SHADOWS = {"흰 바탕 푸른 그림자 (154,169,200) 8 px": lambda: S.white_shadowed(shade=(154, 169, 200)),
                "흰 바탕 푸른 그림자 (167,178,203) 8 px": lambda: S.white_shadowed(shade=(167, 178, 203)),
                "흰 바탕 푸른 그림자 끝 너머 8 px": lambda: S.white_shadowed(shade=(154, 169, 200), angle=45),
                "흰 바탕 푸른 그림자 끝 너머 12 px": lambda: S.white_shadowed(shade=(154, 169, 200), d=12, angle=45)}


@pytest.mark.parametrize("name", list(BLUE_SHADOWS))
def test_배경과_색조가_다른_푸른_그림자는_낟알_끝이_아니어서_계속_뺀다(name):
    """지킴(R114-N2): 4차 판(6b2ec1f)은 흰 바탕의 푸른 그림자(색조가 배경과 달라 그림자 색 판정을 넘음)를 낟알 끝으로 보아
    그 위에 낟알 점을 찍었습니다(앞 두 장면에서 낟알 40알 모두 IoU 0.9 미만). 끝은 몸통을 감싸지 않고 후보 픽셀의 과반이
    몸통 긴 축 투영 범위 밖이어야 합니다. 그림자가 낟알 끝 너머에 붙는 장면(angle=45)은 긴 축 조건을 넘지만 몸통을 감쌉니다."""
    scene = BLUE_SHADOWS[name]()
    r = suggest_samples(scene["rgb"])
    assert r["ok"] and _on(scene, r) == "g", (name, r["points"], r["dropped"])
    assert any(d["why"] == "outside" for d in r["dropped"]), r["dropped"]
    assert r["lost"] == []
    n, good, _ = _measure(scene, r)
    assert (n, good) == (40, 40), name


def test_끝_판정은_몸통을_감싸지_않고_긴_축_끝_너머에_붙은_조각만_끝으로_센다():
    """이상적인 꼴(각도 12가지): 장축 한쪽 끝(몫 0.1~0.5)은 과반이 끝으로 세이고(축과 나란한 타원은 충실도가 같아 세이지
    않기도 함), 옆으로 옮긴 그림자·끝 너머로 옮긴 그림자(거리 3~12 px)·나란한 낟알은 하나도 끝으로 세이지 않습니다."""
    shape = (220, 220)
    tips, others = [], []
    for ang in range(0, 180, 15):
        body = _ellipse(shape, (100, 100), (27, 12), ang)
        ys, xs = np.nonzero(body)
        c, s = math.cos(math.radians(ang)), math.sin(math.radians(ang))
        u = (xs - 100) * c + (ys - 100) * s
        for frac in (0.1, 0.2, 0.3, 0.4, 0.5):
            tip = np.zeros(shape, bool)
            sel = u > 27 * (1 - 2 * frac)
            tip[ys[sel], xs[sel]] = True
            rest = body & ~tip
            tips.append(segment._suggest_attached(rest, rest, [_as_candidate(tip)], [0], tip=True)[3])
        for d in (3, 5, 8, 12):
            for off in ((d, d), (d * c, d * s)):
                shadow = _ellipse(shape, (100 + off[0], 100 + off[1]), (27, 12), ang) & ~body
                others.append(segment._suggest_attached(body, body, [_as_candidate(shadow)], [0], tip=True)[3])
        th = math.radians(ang + 90)
        pair = _ellipse(shape, (100 + 27 * math.cos(th), 100 + 27 * math.sin(th)), (27, 12), ang)
        others.append(segment._suggest_attached(body, body, [_as_candidate(pair)], [0], tip=True)[3])
    assert 2 * sum(tips) > len(tips), tips
    assert sum(others) == 0, others


# ---------------------------------------------------------------------------
# 공개 전 점검 F15: 다시 찾기가 두 번 돌 때 같은 무리를 두 번 적지 않음
# ---------------------------------------------------------------------------
def test_다시_찾기가_두_번_돌아도_같은_물체_무리는_무리_목록과_빠지는_무리에_한_번만_적는다(monkeypatch):
    """다시 찾기 첫 번에 찾고 점을 더하지 않은 무리(콩과 크기가 다른 회색 둥근 물체 40개)는, 첫 번에 점을 더해(콩 눈) 다시
    찾기가 한 번 더 돌면 둘째 번에도 물체로 다시 찾아집니다. 예전에는 같은 물체 무리가 'clusters' 와 'lost' 에 두 번 들어가
    화면 '주의' 의 [자세히] 에 같은 물체가 두 줄로 보였습니다. 점은 그대로입니다(콩 몸통·눈)."""
    scene = S.eyed_beans_gray_discs()
    passes = []
    orig = segment._suggest_object_components

    def spy(binary, chunk_rows=None):
        passes.append(1)
        return orig(binary, chunk_rows=chunk_rows)

    monkeypatch.setattr(segment, "_suggest_object_components", spy)
    r = suggest_samples(scene["rgb"])
    assert len(passes) == 2                                   # 다시 찾기가 두 번 돎(이 장면이 그 길을 지나는지)
    assert r["ok"] and _on(scene, r) == "gg", r["points"]     # 콩 몸통·눈. 둥근 물체 위 점은 없음
    near = [cl for cl in r["clusters"] if cl["stage"] == 2
            and float(segment._suggest_delta([cl["color"]], [S.GRAY_DISC])[0, 0]) < 10]
    assert [cl["n"] for cl in near] == [40], r["clusters"]
    assert [lo["n"] for lo in r["lost"]] == [40], r["lost"]
    # 이 장면에서도 'lost' 의 색은 'clusters' 에 있음(이 장면의 'lost' 는 앞 번 무리에서 나옴. 다시 찾은 무리만 알리는 길은
    # 아래 시험이 지나게 함)
    colors = [list(cl["color"]) for cl in r["clusters"]]
    assert all(list(lo["color"]) in colors for lo in r["lost"]), (r["lost"], r["clusters"])


def test_다시_찾은_같은_물체_무리만_빠지는_무리로_알리면_그_무리도_무리_목록에_적는다(monkeypatch):
    """독립 확인 V5: 다시 찾기 둘째 번의 같은 물체 무리는 'clusters' 에 다시 적지 않습니다. 앞 번의 같은 물체 무리는 알리지
    않고 이 무리만 'lost' 로 알리면, 그 색이 'clusters' 에 없었습니다. 그 길을 지나게 하려고 위 장면에서 앞 번(다시 찾기
    첫 번)의 회색 원판 무리만 낟알답지 않다고 바꿉니다(그러면 앞 번 무리는 알리지 않음). 점은 그대로입니다(콩 몸통·눈)."""
    scene = S.eyed_beans_gray_discs()
    passes = []
    orig_comp = segment._suggest_object_components
    orig_clusters = segment._suggest_clusters

    def spy_comp(binary, chunk_rows=None):
        passes.append(1)
        return orig_comp(binary, chunk_rows=chunk_rows)

    def gray(cl):
        return float(segment._suggest_delta([cl["color"]], [S.GRAY_DISC])[0, 0]) < 10

    def spy_clusters(cands, threshold, keep_containers=False):
        out, first = orig_clusters(cands, threshold, keep_containers=keep_containers)
        if len(passes) == 1:                                  # 다시 찾기 첫 번
            for cl in out:
                if gray(cl):
                    cl["grainlike"] = False
        return out, first

    monkeypatch.setattr(segment, "_suggest_object_components", spy_comp)
    monkeypatch.setattr(segment, "_suggest_clusters", spy_clusters)
    r = suggest_samples(scene["rgb"])
    assert len(passes) == 2                                   # 다시 찾기가 두 번 돎
    assert r["ok"] and _on(scene, r) == "gg", r["points"]     # 콩 몸통·눈
    lost = [lo for lo in r["lost"] if float(segment._suggest_delta([lo["color"]], [S.GRAY_DISC])[0, 0]) < 10]
    assert len(lost) == 1 and lost[0]["n"] >= 39, r["lost"]  # 다시 찾은 무리만 알림(이 길을 지나는지. 39 또는 40 개)
    colors = [list(cl["color"]) for cl in r["clusters"]]
    assert all(list(lo["color"]) in colors for lo in r["lost"]), (r["lost"], r["clusters"])
    stage2 = [cl for cl in r["clusters"] if cl["stage"] == 2 and gray(cl)]
    assert len(stage2) == 2, r["clusters"]                    # 앞 번 무리 한 줄 + 알린 무리 한 줄(두 번 적지 않음)
