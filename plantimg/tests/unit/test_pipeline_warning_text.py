"""analyze_image 의 경고 글 약속(2026-12-08 디자인 기준 docs/DESIGN.md 2.2, 6장 '주의', 7장 문구).

약속(plantimg/pipeline.py 의 BANNER_MAX_CHARS, WARNING_ORDER, NO_SCALE_BANNER, EDGE_SPANS_LIMIT)
- banner: '주의' 라벨 없이 한국어 이유 한 줄. 40자 이하, 줄바꿈 없음, cp949 로 인코딩됨, 느낌표 없음.
  no_scale 은 NO_SCALE_BANNER('축척 없음: 길이·면적이 px 단위입니다') 그대로, edge_midtone_category 는
  "흐린 테두리가 '<범주 B 이름>' 범주로 잡힐 수 있습니다"(이름이 길면 앞부분 + '…'), split_suspect 는
  '분리 조각 n개는 낟알이 아닐 수 있습니다(번호 옆 ?)'.
  단, 이 사진의 근거(details[EDGE_EVIDENCE_KEY])가 0 인 edge_midtone_category 는 level 'info', banner ''(사용자 결정
  V-D1-01. 자세한 시험은 tests/unit/test_pipeline_midtone_evidence.py). 그래서 banner 글자를 보는 시험은 덩어리의
  바깥 1 px 을 '배'로 칠한 판(cluster_scene(rim='배'), 근거 > 0)을 씁니다.
- 순서: no_scale → edge_midtone_category(범주 순서) → split_suspect. conditions['warnings'] 도 같은 순서.
- message·advice: 각각 WARNING_MAX_SENTENCES(3) 문장 이하이고 한 문장에 한 뜻(DESIGN 7장, 독립 검증 CORE-3).
  한 문장에 한 뜻은 one_meaning 으로 봅니다: 따옴표 안 범주 이름을 빼고, 한글 바로 뒤에 쉼표가 오는 꼴(두 뜻을
  쉼표로 잇는 '~되어,', '~므로,', '~하고,', '~하시고,', '~수도,')과 끝난 일 두 개를 잇는 '~었고/았고/였고/했고/시고'
  가 없어야 합니다. code 마다 문장 수는 정해져 있습니다(EXPECTED_SENTENCES).
  예전(f339e01) 글 "…'배'로 분류되어, 테두리가 흐리면 …", "…경고가 나오므로, QA 그림에서 …",
  "QA 그림에서 확인하시고, …", "…한 물체로 두었고 보정하지 않았습니다." 는 이 검사에 걸립니다.
- no_scale 의 advice 는 할 일을 시키는 꼴(DESIGN 7장 '어떻게 하면 되는지')입니다.
- 범주 이름이 느낌표 등을 빼고 비거나 빈칸뿐이면 글에는 '범주 N'(N = details['category_index'] + 1)으로 적고
  빈 따옴표('')를 쓰지 않습니다(독립 검증 V-11). details 에는 원래 이름 그대로.
- 분리 의심 번호는 message 에 앞의 5개 + '외 n개', 전체는 details['labels'].
- details['spans']: (배경 범주, 배경 표본, A, 모형) 묶음으로 줄이고 EDGE_SPANS_LIMIT(64)개에서 자름. 묶음의
  t 최소·최대는 줄이기 전 값과 같고, (배경 범주, A) 짝의 전체 범위는 details['pairs'] 에 그대로 남음.

기대값의 출처: banner 글자는 이 약속(주 세션이 정한 글자)을 그대로 적은 것입니다. 섞는 비의 범위는
_midtone_spans(줄이기 전 목록)와 tests/acceptance/test_a05_color_known_limits.py 의 독립 계산(sRGB 그대로 섞음)과
견줍니다. 이 파일의 시험은 a236d4a 판(영문 banner, 색 → 분리 → 축척 순서, spans 수천 개)에서는 실패합니다.
문장 수·한 문장에 한 뜻·'범주 N'·no_scale 권고를 보는 시험은 f339e01 판에서 실패합니다.
"""

import json
import re

import numpy as np
import pytest
from scipy import ndimage as ndi

from plantimg import pipeline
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


# 한 문장에 두 뜻을 잇는 꼴(DESIGN 7장 '한 문장에 한 뜻'). 따옴표 안 범주 이름은 사용자가 정한 글이라 빼고 봅니다.
#  - 한글 바로 뒤의 쉼표: '분류되어,', '나오므로,', '확인하시고,', '조각일 수도,' 처럼 쉼표로 절을 잇는 꼴.
#    (번호 목록 '1, 2', 따옴표로 끝나는 이름 목록 "'배유', 배경(…)" 은 한글 뒤가 아니라 걸리지 않습니다.)
#  - 끝난 일 두 개를 잇는 '~었고·았고·였고·했고·시고'(예: '두었고 보정하지 않았습니다').
_COMMA_JOIN = re.compile(r"[가-힣],")
_DONE_AND = re.compile(r"(?:었|았|였|했|시)고(?=[\s,])")


def one_meaning_problems(text):
    """한 문장에 한 뜻을 어기는 자리 목록(없으면 빈 목록)."""
    bare = re.sub(r"'[^']*'", "''", text)
    return [m.group(0) for m in _COMMA_JOIN.finditer(bare)] + [m.group(0) for m in _DONE_AND.finditer(bare)]


# code(와 권고의 갈래)마다 문장 수: (message, advice)
EXPECTED_SENTENCES = {
    "no_scale": (1, 1),
    "edge_midtone_category": (3, (2, 3)),        # advice: 예를 들거나 배경만 바꾸라는 갈래 2, 예를 들 수 없는 갈래 3
    "split_suspect": (2, 3),
}


def check_text(w):
    b = w["banner"]
    if b == "":
        # 사용자 결정 V-D1-01: banner 가 빈 글인 것은 이 사진의 근거가 0 인 흐린 테두리 경고(level 'info')뿐입니다.
        assert w["code"] == "edge_midtone_category" and w["level"] == "info", w
        assert w["details"][pipeline.EDGE_EVIDENCE_KEY] == 0, w["details"]
    else:
        assert isinstance(b, str) and 0 < len(b) <= BANNER_MAX_CHARS == 40, (len(b), b)
    assert "\n" not in b and "\r" not in b, b
    assert "!" not in b and "\uff01" not in b and not b.startswith("주의"), b
    assert "''" not in b, b
    b.encode("cp949")
    for text in (w["message"], w["advice"]):
        text.encode("cp949")
        assert "!" not in text and sentences(text) <= pipeline.WARNING_MAX_SENTENCES == 3, text
        assert one_meaning_problems(text) == [], text
        assert "''" not in text, text
    n_msg, n_adv = EXPECTED_SENTENCES[w["code"]]
    assert sentences(w["message"]) == n_msg, w["message"]
    assert sentences(w["advice"]) in (n_adv if isinstance(n_adv, tuple) else (n_adv,)), w["advice"]


def cluster_scene(n_clusters=1, colors=BLACK, body="배유", rim=None):
    """세 원 덩어리(가운데 쐐기가 생김) n_clusters 개를 가로로 늘어놓은 장면. (rgb, 표본색).

    rim 에 범주 이름을 주면 덩어리의 바깥 1 px 테두리(8-이웃 침식으로 빠지는 픽셀)를 그 범주 색으로 칠합니다.
    배경과 body 사이에 낀 rim 범주 픽셀이 생겨 흐린 테두리 경고의 근거(details[EDGE_EVIDENCE_KEY])가 0 보다 커집니다
    (사용자 결정 V-D1-01: 근거가 있어야 level 'warning' 과 banner 가 붙음). rim 도 물체 범주라 물체 마스크는 같고,
    그래서 분리·계측 결과도 rim 이 없을 때와 같습니다. rim 이 없으면(예전 그대로) 이 장면에는 근거가 없습니다.
    """
    mask, _ = disc_scene(30, 3, 3, True)
    h, w = mask.shape
    big = np.zeros((h, w * n_clusters), dtype=bool)
    for i in range(n_clusters):
        big[:, i * w:(i + 1) * w] = mask
    rgb = np.empty(big.shape + (3,), dtype=np.uint8)
    rgb[...] = colors["배경"]
    rgb[big] = colors[body]
    if rim is not None:
        edge = big & ~ndi.binary_erosion(big, structure=np.ones((3, 3), dtype=bool), border_value=0)
        rgb[edge] = colors[rim]
    return rgb, dict(colors)


SPLIT = {"split": True, "exclude_edges": False}


# ---------------------------------------------------------------------------
# 세 code 의 banner 글자와 순서
# ---------------------------------------------------------------------------

def test_세_경고가_모두_나오면_축척_색_분리_순서이고_banner_는_정해진_글자다():
    rgb, samples = cluster_scene(1, rim="배")      # 근거가 있는 판(V-D1-01)
    r = analyze_image(rgb, samples, settings=SPLIT)                       # 축척 없음
    # Phase 9(2026-12-21): WARNING_ORDER 에 실제 스캔 경고 code 다섯이 더해졌습니다. 예전에는 이 장면의 code 가
    # WARNING_ORDER 전체와 같다고 보았습니다(== WARNING_ORDER == 세 code). 이제는 이 장면의 세 code 가 예전 그대로이고,
    # WARNING_ORDER 안에서도 같은 순서인지 봅니다(새 code 는 이 장면에서 나오지 않습니다).
    three = ("no_scale", "edge_midtone_category", "split_suspect")
    assert tuple(w["code"] for w in r["warnings"]) == three
    assert tuple(c for c in WARNING_ORDER if c in three) == three
    assert [c["code"] for c in r["conditions"]["warnings"]] == list(three)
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
    # 범주마다 이 사진의 근거가 있게 합니다(V-D1-01: 근거가 없는 범주는 level 'info', banner ''):
    # 덩어리의 바깥 1 px 은 '배'(배경과 '배유' 사이), 빈 자리의 12 × 12 '흰점' 네모는 바깥 1 px 을 '배유'(배경과
    # '흰점' 사이)로 칠합니다.
    rgb, _ = cluster_scene(1, rim="배")
    assert (rgb[3:19, 153:169] == BLACK["배경"]).all()                # 네모(와 둘레 2 px)는 빈 배경 자리
    rgb[5:17, 155:167] = BLACK["배유"]
    rgb[6:16, 156:166] = samples["흰점"]
    r = analyze_image(rgb, samples, mm_per_px=S600)
    mids = [w for w in r["warnings"] if w["code"] == "edge_midtone_category"]
    assert [w["details"]["category"] for w in mids] == targets
    assert all(w["details"][pipeline.EDGE_EVIDENCE_KEY] > 0 and w["level"] == "warning" for w in mids)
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
    rgb, _ = cluster_scene(1, rim="배")      # 근거가 있는 판(V-D1-01)
    r = analyze_image(rgb, samples, mm_per_px=S600)
    (w,) = r["warnings"]
    assert w["details"]["category"] == name                          # details 에는 원래 이름 그대로
    assert w["banner"] == "흐린 테두리가 '%s' 범주로 잡힐 수 있습니다" % shown
    assert len(w["banner"]) == min(24 + len(shown), 40)
    check_text(w)


# ---------------------------------------------------------------------------
# message·advice
# ---------------------------------------------------------------------------

def test_흐린_테두리_경고의_message_는_세_문장이고_근거는_details_에_있다():
    scene = synth.scene_grains_black_bg(600)
    r = analyze_image(scene["rgb"], scene["colors"], mm_per_px=S600)
    (w,) = r["warnings"]
    d = w["details"]
    # 한 문장에 한 뜻: (1) 분류 사실 (2) 면적 영향 (3) 이 사진의 근거(독립 검증 CORE-3).
    assert w["message"] == (
        "배경과 '배유' 사이의 중간색이 '배'로 분류됩니다. "
        "테두리가 흐리면 '배' 면적이 실제보다 커질 수 있습니다. "
        "이 사진에서는 물체 안 '배' 픽셀 %d개 가운데 %d개(%.1f %%)가 배경에서 2 px 안의 테두리에 있습니다."
        % (d["category_px_in_objects"], d["category_px_in_band"], d["category_band_share_pct"]))
    assert sentences(w["message"]) == 3 and sentences(w["advice"]) == 2
    assert w["advice"] == "배경을 '배'·'배유' 모두와 다른 색(예: 파랑)으로 바꿔 찍으면 줄어듭니다. 값은 보정하지 않았습니다."
    # 섞는 비의 범위와 'A 가까이' 수는 message 에서 빼고 details 에만 둡니다(f339e01 이전 message 는 최대 316자).
    assert "섞는 비" not in w["message"] and len(w["message"]) <= 160
    assert {"pairs", "category_px_in_band_near_from", "band_definition"} <= set(d)
    check_text(w)


def test_분리_의심이_5개를_넘으면_message_에는_앞의_5개와_외_n개_details_에는_전체():
    rgb, samples = cluster_scene(7, colors={"배경": (40, 80, 200), "낟알": (205, 180, 120)}, body="낟알")
    r = analyze_image(rgb, samples, mm_per_px=S600, settings=SPLIT)
    # Phase 10(2026-12-22): 이 장면은 물체가 28개라 짧은 쐐기 조각 7개에 '싸라기 의심'(short_pieces) 알림도 붙습니다
    # (화면·QA 그림의 글자는 우선순위가 높은 '?'). 이 시험은 분리 의심 글만 봅니다.
    (w,) = [x for x in r["warnings"] if x["code"] not in ("odd_shape_objects", "short_pieces")]
    labels = w["details"]["labels"]
    flagged = [o["label"] for o in r["objects"] if "split_suspect" in o["flags"]]
    assert labels == flagged and len(labels) == 7
    assert "물체 7개(번호 %s 외 2개)" % ", ".join(str(k) for k in labels[:5]) in w["message"]
    assert str(labels[5]) not in re.findall(r"\(번호 ([^)]*)\)", w["message"])[0].split(", ")
    assert w["banner"] == "분리 조각 7개는 낟알이 아닐 수 있습니다(번호 옆 ?)"
    assert sentences(w["message"]) == 2 and sentences(w["advice"]) == 3
    assert "낟알 아닌 조각" in w["message"] and "둘러싸인 낟알" in w["message"]
    assert w["message"].endswith(
        "덩어리 가운데에 생긴 낟알 아닌 조각이거나 사방이 다른 낟알에 둘러싸인 낟알일 수 있습니다.")
    assert w["advice"] == ("QA 그림에서 확인해 주십시오. 낟알이 아니면 화면에서 빼 주십시오. "
                           "값은 보정하지 않고 ImageJ와 같이 한 물체로 두었습니다.")
    check_text(w)


# ---------------------------------------------------------------------------
# 한 문장에 한 뜻(DESIGN 7장, 독립 검증 CORE-3)과 할 일을 시키는 권고
# ---------------------------------------------------------------------------

# f339e01 판의 글(이 판에서 고친 것). 검사 one_meaning_problems 가 이것들을 잡는지 먼저 봅니다.
OLD_TEXTS = [
    "배경과 '배유' 사이의 중간색이 '배'로 분류되어, 테두리가 흐리면 '배' 면적이 실제보다 커질 수 있습니다.",
    "이 표본색 조합은 파랑·검정·흰색 배경에서도 흐린 테두리 경고가 나오므로, QA 그림에서 테두리에 잡힌 '배' 픽셀을 "
    "확인해 주십시오. 값은 보정하지 않았습니다.",
    "덩어리 가운데에 생긴 낟알 아닌 조각일 수도, 사방이 다른 낟알에 둘러싸인 낟알일 수도 있습니다.",
    "QA 그림에서 확인하시고, 낟알이 아니면 화면에서 빼 주십시오.",
    "값은 ImageJ와 같이 한 물체로 두었고 보정하지 않았습니다.",
]


@pytest.mark.parametrize("text", OLD_TEXTS)
def test_한_문장에_한_뜻_검사는_예전_글의_두_뜻_연결을_잡는다(text):
    assert one_meaning_problems(text) != [], text


def test_한_문장에_한_뜻_검사는_목록과_따옴표_안_이름은_잡지_않는다():
    ok = ["번호 옆 '?' 물체 7개(번호 1, 2, 3, 4, 5 외 2개)는 둘레의 대부분이 분리선이나 다른 조각과 맞닿아 있습니다.",
          "배경과 '배유', 배경('그림자')과 '배유' 사이의 중간색이 '배'로 분류됩니다.",
          "배경과 '배,유' 사이의 중간색이 '되어, 고'로 분류됩니다.",
          "값은 보정하지 않고 ImageJ와 같이 한 물체로 두었습니다.",
          "축척이 없어 길이·면적을 px 단위로 냈습니다."]
    for text in ok:
        assert one_meaning_problems(text) == [], text


def _all_branch_texts():
    """세 code 와 권고의 세 갈래를 모두 낸 (code, message, advice) 목록.

    아래 두 장면의 흐린 테두리 경고는 이 사진의 근거가 0 이라 level 'info' 이고, 권고는 근거 0 의 한 갈래입니다(독립
    확인 VI-06). 근거가 있을 때의 갈래(예를 듦, 예를 들 수 없음)는 같은 경고의 details['backdrop_check'] 로
    _midtone_advice 를 불러 냅니다(message 는 없음)."""
    out = []
    rgb, samples = cluster_scene(1)
    r = analyze_image(rgb, samples, settings=SPLIT)                       # 축척 없음 + 흐린 테두리(예) + 분리 의심
    out += [(w["code"], w["message"], w["advice"]) for w in r["warnings"]]
    c01 = dict(synth.C01_COLORS)                                          # 예를 들 수 없는 갈래
    rgb2 = np.empty((60, 60, 3), np.uint8)
    rgb2[...] = c01["배경"]
    rgb2[20:40, 20:40] = c01["배유"]
    r2 = analyze_image(rgb2, c01, mm_per_px=S600, recipe="잎")
    out += [(w["code"], w["message"], w["advice"]) for w in r2["warnings"]]
    for res in (r, r2):
        for w in res["warnings"]:
            if w["code"] == "edge_midtone_category":
                d = w["details"]
                froms = list(dict.fromkeys(p["from"] for p in d["pairs"]))
                out.append(("edge_midtone_category", None,
                            pipeline._midtone_advice(d["category"], froms, d["backdrop_check"],
                                                     names=res["category_names"], has_evidence=True)))
    plain = pipeline._midtone_advice("배", ["배유"], None)                 # 예 없이 배경만 바꾸라는 갈래
    out.append(("edge_midtone_category", None, plain))
    return out


def test_세_code_와_권고의_세_갈래_모두_한_문장에_한_뜻이고_문장_수가_정해져_있다():
    texts = _all_branch_texts()
    advices = {}
    for code, message, advice in texts:
        n_msg, n_adv = EXPECTED_SENTENCES[code]
        if message is not None:
            assert sentences(message) == n_msg <= pipeline.WARNING_MAX_SENTENCES, message
            assert one_meaning_problems(message) == [], message
        assert sentences(advice) in (n_adv if isinstance(n_adv, tuple) else (n_adv,)), advice
        assert sentences(advice) <= pipeline.WARNING_MAX_SENTENCES, advice
        assert one_meaning_problems(advice) == [], advice
        advices.setdefault(code, []).append(advice)
    edge = advices["edge_midtone_category"]
    assert "배경을 '배'·'배유' 모두와 다른 색(예: 파랑)으로 바꿔 찍으면 줄어듭니다. 값은 보정하지 않았습니다." in edge
    assert ("이 표본색 조합은 파랑·검정·흰색 배경에서도 흐린 테두리 경고가 나옵니다. "
            "QA 그림에서 테두리에 잡힌 '배' 픽셀을 확인해 주십시오. 값은 보정하지 않았습니다.") in edge
    assert "배경을 '배'·'배유' 모두와 다른 색으로 바꿔 찍으면 줄어듭니다. 값은 보정하지 않았습니다." in edge
    assert ("테두리가 흐린 사진이면 QA 그림에서 테두리에 잡힌 '배' 픽셀을 확인해 주십시오. "
            "두껍게 낀 '배' 층은 이 판정의 근거로 세지 않습니다. 값은 보정하지 않았습니다.") in edge     # 근거 0(VI-06·VE-02)
    assert all(a.endswith(" 값은 보정하지 않았습니다.") for a in edge)


def test_축척_없음의_권고는_할_일을_시키는_꼴이고_banner_는_그대로다():
    rgb, samples = cluster_scene(1, colors={"배경": (40, 80, 200), "낟알": (205, 180, 120)}, body="낟알")
    r = analyze_image(rgb, samples)
    (w,) = r["warnings"]
    assert w["code"] == "no_scale" and w["banner"] == NO_SCALE_BANNER == "축척 없음: 길이·면적이 px 단위입니다"
    assert w["message"] == "축척이 없어 길이·면적을 px 단위로 냈습니다."
    # DESIGN 7장의 예("…도구 막대의 축척에 dpi를 입력해 주세요.")처럼 할 일로 끝납니다. 이 경고는 화면·도구 어디서나
    # 쓰이므로 특정 화면 자리 이름(도구 막대 등)은 넣지 않습니다.
    assert w["advice"] == "mm 단위로 내려면 사진의 dpi를 입력하거나 자로 축척을 정해 주십시오."
    assert w["advice"].endswith("주십시오.") and "도구 막대" not in w["advice"]
    check_text(w)


# ---------------------------------------------------------------------------
# 비게 되는 범주 이름(독립 검증 V-11)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("name", ["!", "!!", "", " ", "\n\t", "!\n!", "！", "¡ ", "​"])
def test_범주_이름이_비게_되면_빈_따옴표_대신_범주_번호로_적는다(name):
    # '범주 N' 의 N = details['category_index'] + 1 = samples 에 넣은 순서(배경 포함)에서 1 부터 센 자리.
    samples = {"배경": BLACK["배경"], "배유": BLACK["배유"], name: BLACK["배"]}
    rgb, _ = cluster_scene(1, rim="배")      # 근거가 있는 판(V-D1-01)
    r = analyze_image(rgb, samples, mm_per_px=S600)
    (w,) = r["warnings"]
    d = w["details"]
    assert d["category"] == name and d["category_index"] == 2         # details 에는 원래 이름 그대로
    assert w["banner"] == "흐린 테두리가 '범주 3' 범주로 잡힐 수 있습니다"
    assert w["message"].startswith("배경과 '배유' 사이의 중간색이 '범주 3'(으)로 분류됩니다. "
                                   "테두리가 흐리면 '범주 3' 면적이 실제보다 커질 수 있습니다. ")
    assert w["advice"].startswith("배경을 '범주 3'·'배유' 모두와 다른 색")
    for text in (w["banner"], w["message"], w["advice"]):
        assert "''" not in text and "' '" not in text, text
    check_text(w)


def test_비게_되는_이름이_배경이나_A_범주여도_자기_자리_번호로_적는다():
    # A 범주('!!', 2번째)와 B 범주(빈 글, 3번째)가 둘 다 비게 되는 이름이면 각자 자기 번호로 적습니다.
    samples = {"배경": BLACK["배경"], "!!": BLACK["배유"], "": BLACK["배"]}
    rgb, _ = cluster_scene(1, rim="배")      # 근거가 있는 판(V-D1-01)
    r = analyze_image(rgb, samples, mm_per_px=S600)
    (w,) = r["warnings"]
    assert w["details"]["category"] == "" and w["details"]["pairs"][0]["from"] == "!!"
    assert w["banner"] == "흐린 테두리가 '범주 3' 범주로 잡힐 수 있습니다"
    assert w["message"].startswith("배경과 '범주 2' 사이의 중간색이 '범주 3'(으)로 분류됩니다.")
    assert w["advice"].startswith("배경을 '범주 3'·'범주 2' 모두와 다른 색")
    check_text(w)
    # 배경 범주의 이름이 비게 되면 '배경('범주 1')' 로 적습니다(배경 범주가 '배경' 이 아닐 때의 꼴).
    samples = {"!": BLACK["배경"], "배유": BLACK["배유"], "배": BLACK["배"]}
    r = analyze_image(rgb, samples, mm_per_px=S600, background="!")
    (w,) = [x for x in r["warnings"] if x["code"] == "edge_midtone_category"]
    assert w["message"].startswith("배경('범주 1')과 '배유' 사이의 중간색이 '배'로 분류됩니다.")
    assert w["details"]["pairs"][0]["background"] == "!"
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
