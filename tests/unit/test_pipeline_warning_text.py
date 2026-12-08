"""analyze_image 의 경고 글 약속(2026-12-08 디자인 기준 docs/DESIGN.md 2.2, 6장 '주의', 7장 문구).

약속(plantimg/pipeline.py 의 BANNER_MAX_CHARS, WARNING_ORDER, NO_SCALE_BANNER, EDGE_SPANS_LIMIT)
- banner: '주의' 라벨 없이 한국어 이유 한 줄. 40자 이하, 줄바꿈 없음, cp949 로 인코딩됨, 느낌표 없음.
  no_scale 은 NO_SCALE_BANNER('축척 없음: 길이·면적이 px 단위입니다') 그대로, edge_midtone_category 는
  "흐린 테두리가 '<범주 B 이름>' 범주로 잡힐 수 있습니다"(이름이 길면 앞부분 + '…'), split_suspect 는
  '분리 조각 n개는 낟알이 아닐 수 있습니다(번호 옆 ?)'.
- 순서: no_scale → edge_midtone_category(범주 순서) → split_suspect. conditions['warnings'] 도 같은 순서.
- message·advice: 두 문장 이하. 분리 의심 번호는 message 에 앞의 5개 + '외 n개', 전체는 details['labels'].
- details['spans']: (배경 범주, 배경 표본, A, 모형) 묶음으로 줄이고 EDGE_SPANS_LIMIT(64)개에서 자름. 묶음의
  t 최소·최대는 줄이기 전 값과 같고, (배경 범주, A) 짝의 전체 범위는 details['pairs'] 에 그대로 남음.

기대값의 출처: banner 글자는 이 약속(주 세션이 정한 글자)을 그대로 적은 것입니다. 섞는 비의 범위는
_midtone_spans(줄이기 전 목록)와 tests/acceptance/test_a05_color_known_limits.py 의 독립 계산(sRGB 그대로 섞음)과
견줍니다. 이 파일의 시험은 a236d4a 판(영문 banner, 색 → 분리 → 축척 순서, spans 수천 개)에서는 실패합니다.
"""

import json
import re

import numpy as np
import pytest

from plantimg.pipeline import (
    BANNER_MAX_CHARS,
    EDGE_SPANS_LIMIT,
    NO_SCALE_BANNER,
    WARNING_ORDER,
    _midtone_spans,
    analyze_image,
)
from tests.acceptance import synth
from tests.acceptance.test_a05_color_known_limits import mixed_colors_going_to
from tests.unit.test_pipeline_split_suspect import disc_scene

S600 = 25.4 / 600
BLACK = synth.BLACK_BG_COLORS                  # 배경(검정), 배유, 배


def sentences(text):
    """마침표·물음표·느낌표 뒤에 빈칸이나 글 끝이 오는 곳으로 나눈 문장 수(82.6 같은 소수점은 나누지 않음)."""
    return len([p for p in re.split(r"[.?!](?:\s+|$)", text) if p.strip()])


def check_text(w):
    b = w["banner"]
    assert isinstance(b, str) and 0 < len(b) <= BANNER_MAX_CHARS == 40, (len(b), b)
    assert "\n" not in b and "\r" not in b, b
    assert "!" not in b and "\uff01" not in b and not b.startswith("주의"), b
    b.encode("cp949")
    for text in (w["message"], w["advice"]):
        text.encode("cp949")
        assert "!" not in text and sentences(text) <= 2, text


def cluster_scene(n_clusters=1, colors=BLACK, body="배유"):
    """세 원 덩어리(가운데 쐐기가 생김) n_clusters 개를 가로로 늘어놓은 장면. (rgb, 표본색)."""
    mask, _ = disc_scene(30, 3, 3, True)
    h, w = mask.shape
    big = np.zeros((h, w * n_clusters), dtype=bool)
    for i in range(n_clusters):
        big[:, i * w:(i + 1) * w] = mask
    rgb = np.empty(big.shape + (3,), dtype=np.uint8)
    rgb[...] = colors["배경"]
    rgb[big] = colors[body]
    return rgb, dict(colors)


SPLIT = {"split": True, "exclude_edges": False}


# ---------------------------------------------------------------------------
# 세 code 의 banner 글자와 순서
# ---------------------------------------------------------------------------

def test_세_경고가_모두_나오면_축척_색_분리_순서이고_banner_는_정해진_글자다():
    rgb, samples = cluster_scene(1)
    r = analyze_image(rgb, samples, settings=SPLIT)                       # 축척 없음
    assert tuple(w["code"] for w in r["warnings"]) == WARNING_ORDER == (
        "no_scale", "edge_midtone_category", "split_suspect")
    assert [c["code"] for c in r["conditions"]["warnings"]] == list(WARNING_ORDER)
    no_scale, midtone, suspect = r["warnings"]
    assert no_scale["banner"] == NO_SCALE_BANNER == "축척 없음: 길이·면적이 px 단위입니다"
    assert midtone["banner"] == "흐린 테두리가 '배' 범주로 잡힐 수 있습니다"
    n = len(suspect["details"]["labels"])
    assert n >= 1 and suspect["banner"] == "분리 조각 %d개는 낟알이 아닐 수 있습니다(번호 옆 ?)" % n
    for w in r["warnings"]:
        check_text(w)
    # 축척을 주면 no_scale 만 빠지고 나머지 순서는 같습니다.
    mm = analyze_image(rgb, samples, mm_per_px=S600, settings=SPLIT)
    assert [w["code"] for w in mm["warnings"]] == ["edge_midtone_category", "split_suspect"]


def test_범주가_여럿이면_범주_순서로_하나씩이고_banner_마다_자기_범주_이름이_있다():
    # 검정 배경과 '배유'·'흰점' 사이 중간색은 '배' 로, 검정 배경과 '흰점' 사이 중간색은 '배유' 로도 갑니다
    # (_midtone_spans 로 확인: ('배유', '배'), ('흰점', '배'), ('흰점', '배유')).
    samples = {"배경": BLACK["배경"], "배유": BLACK["배유"], "배": BLACK["배"], "흰점": (250, 250, 250)}
    spans = _midtone_spans(samples, list(samples), ["배경"])
    targets = sorted({s["to"] for s in spans}, key=list(samples).index)
    assert len(targets) >= 2
    rgb, _ = cluster_scene(1)
    r = analyze_image(rgb, samples, mm_per_px=S600)
    mids = [w for w in r["warnings"] if w["code"] == "edge_midtone_category"]
    assert [w["details"]["category"] for w in mids] == targets
    for w in mids:
        assert w["banner"] == "흐린 테두리가 '%s' 범주로 잡힐 수 있습니다" % w["details"]["category"]
        assert "'%s'" % w["details"]["category"] in w["message"]
        check_text(w)


@pytest.mark.parametrize("name, shown", [
    ("배" * 16, "배" * 16),                                   # 16자는 그대로(banner 40자)
    ("배" * 17, "배" * 15 + "\u2026"),                         # 17자부터 앞 15자 + '…'
    ("아주긴범주이름" * 6, ("아주긴범주이름" * 6)[:15] + "\u2026"),
    ("embryo region of interest #1", "embryo region o\u2026"),
    ("배!\n\U0001F600점", "배 ?점"),                            # 느낌표 빼고, 줄바꿈은 빈칸, cp949 밖 글자는 '?'
])
def test_범주_이름이_길거나_못_쓰는_글자가_있으면_줄이거나_바꿔_40자_안에_맞춘다(name, shown):
    samples = {"배경": BLACK["배경"], "배유": BLACK["배유"], name: BLACK["배"]}
    rgb, _ = cluster_scene(1)
    r = analyze_image(rgb, samples, mm_per_px=S600)
    (w,) = r["warnings"]
    assert w["details"]["category"] == name                          # details 에는 원래 이름 그대로
    assert w["banner"] == "흐린 테두리가 '%s' 범주로 잡힐 수 있습니다" % shown
    assert len(w["banner"]) == min(24 + len(shown), 40)
    check_text(w)


# ---------------------------------------------------------------------------
# message·advice
# ---------------------------------------------------------------------------

def test_흐린_테두리_경고의_message_는_두_문장이고_근거는_details_에_있다():
    scene = synth.scene_grains_black_bg(600)
    r = analyze_image(scene["rgb"], scene["colors"], mm_per_px=S600)
    (w,) = r["warnings"]
    d = w["details"]
    assert sentences(w["message"]) == 2 and sentences(w["advice"]) == 2
    assert w["message"].startswith("배경과 '배유' 사이의 중간색이 '배'로 분류되어")
    assert ("물체 안 '배' 픽셀 %d개 가운데 %d개(%.1f %%)" % (d["category_px_in_objects"], d["category_px_in_band"],
                                                       d["category_band_share_pct"])) in w["message"]
    assert w["advice"] == "배경을 '배'·'배유' 모두와 다른 색(예: 파랑)으로 바꿔 찍으면 줄어듭니다. 값은 보정하지 않았습니다."
    # 섞는 비의 범위와 'A 가까이' 수는 message 에서 빼고 details 에만 둡니다(예전 message 는 세 문장, 최대 316자).
    assert "섞는 비" not in w["message"] and len(w["message"]) <= 160
    assert {"pairs", "category_px_in_band_near_from", "band_definition"} <= set(d)


def test_분리_의심이_5개를_넘으면_message_에는_앞의_5개와_외_n개_details_에는_전체():
    rgb, samples = cluster_scene(7, colors={"배경": (40, 80, 200), "낟알": (205, 180, 120)}, body="낟알")
    r = analyze_image(rgb, samples, mm_per_px=S600, settings=SPLIT)
    (w,) = r["warnings"]
    labels = w["details"]["labels"]
    flagged = [o["label"] for o in r["objects"] if "split_suspect" in o["flags"]]
    assert labels == flagged and len(labels) == 7
    assert "물체 7개(번호 %s 외 2개)" % ", ".join(str(k) for k in labels[:5]) in w["message"]
    assert str(labels[5]) not in re.findall(r"\(번호 ([^)]*)\)", w["message"])[0].split(", ")
    assert w["banner"] == "분리 조각 7개는 낟알이 아닐 수 있습니다(번호 옆 ?)"
    assert sentences(w["message"]) == 2 and sentences(w["advice"]) == 2
    assert "낟알 아닌 조각" in w["message"] and "둘러싸인 낟알" in w["message"]
    assert "보정하지 않았습니다" in w["advice"]
    check_text(w)


# ---------------------------------------------------------------------------
# details['spans'] 의 상한과 남는 정보
# ---------------------------------------------------------------------------

def _many_samples():
    rng = np.random.default_rng(11)
    bg = np.clip(np.array(BLACK["배경"]) + rng.integers(-8, 9, size=(40, 3)), 0, 255).tolist()
    body = np.clip(np.array(BLACK["배유"]) + rng.integers(-10, 11, size=(6, 3)), 0, 255).tolist()
    return {"배경": bg, "배유": body, "배": BLACK["배"]}


def test_표본이_많아도_spans_는_상한_안이고_묶음의_최소_최대는_줄이기_전과_같다():
    samples = _many_samples()
    names = list(samples)
    full = [s for s in _midtone_spans(samples, names, ["배경"]) if s["to"] == "배"]
    rgb, _ = cluster_scene(1)
    r = analyze_image(rgb, samples, mm_per_px=S600)
    (w,) = r["warnings"]
    d = w["details"]
    assert d["spans_sample_pairs"] == len(full) > 200                    # 줄이기 전: 표본 짝마다 하나
    assert d["spans_limit"] == EDGE_SPANS_LIMIT == 64
    assert d["spans_total"] > EDGE_SPANS_LIMIT and len(d["spans"]) == EDGE_SPANS_LIMIT
    assert len(json.dumps(d, ensure_ascii=False)) < 20000
    keys = [(s["background"], s["background_sample"], s["from"], s["model"]) for s in d["spans"]]
    assert len(set(keys)) == len(keys)
    for s in d["spans"]:
        same = [f for f in full if (f["background"], f["background_sample"], f["from"], f["model"])
                == (s["background"], s["background_sample"], s["from"], s["model"])]
        assert s["to"] == "배" and s["n_from_samples"] == len(same)
        assert (s["t_min"], s["t_max"]) == (min(f["t_min"] for f in same), max(f["t_max"] for f in same))
        assert s["n_steps_max"] == max(f["n_steps"] for f in same)
    # (배경 범주, A) 짝의 전체 범위는 자르지 않습니다.
    (pair,) = d["pairs"]
    assert (pair["t_min"], pair["t_max"]) == (min(f["t_min"] for f in full), max(f["t_max"] for f in full))
    for model in ("srgb", "linear"):
        got = [f for f in full if f["model"] == model]
        assert pair["by_model"][model] == [min(f["t_min"] for f in got), max(f["t_max"] for f in got)]


def test_표본이_적으면_spans_는_자르지_않고_a05_의_독립_계산과_같은_범위가_details_에_남는다():
    scene = synth.scene_grains_black_bg(600)
    r = analyze_image(scene["rgb"], scene["colors"], mm_per_px=S600)
    d = r["warnings"][0]["details"]
    ref = mixed_colors_going_to(BLACK, "배경", "배유", "배")
    srgb = [s for s in d["spans"] if s["model"] == "srgb"]
    assert len(srgb) == 1 and d["spans_total"] == len(d["spans"]) <= EDGE_SPANS_LIMIT
    assert srgb[0]["t_min"] == pytest.approx(ref[0], abs=0.005)
    assert srgb[0]["t_max"] == pytest.approx(ref[1], abs=0.005)
    assert d["pairs"][0]["by_model"]["srgb"] == [srgb[0]["t_min"], srgb[0]["t_max"]]
