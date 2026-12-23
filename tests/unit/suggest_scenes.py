"""Phase 11 표본 자동 제안(segment.suggest_samples, 규칙 S2·S3) 시험의 합성 장면. 실제 사진이 아닙니다.

장면은 모두 이 파일이 그립니다. 크기는 A4 를 200 dpi 로 스캔한 꼴(2338 × 1653 px)에 배율 k 를 곱한 것입니다(시험은 시간을
줄이려고 k = 0.5 를 씁니다). 낟알은 반지름 27k × 12k px 타원이고 가운데가 조금 밝습니다(가장자리 0.88배 → 가운데 1.0배).
그린 뒤 가우스 번짐(σ 1 px)과 잡음(표준편차 4)을 더합니다. 번짐 때문에 두 색이 맞닿은 곳에 중간색 테두리가 생깁니다
(회색 종이와 흰 여백 사이의 닫힌 고리 등. 계획 v2 의 지킴 가가 막으려는 꼴).

장면마다 정답을 함께 둡니다.
- 'grains'  : 낟알 번호 영상(int32, 0 = 낟알 아님). 낟알 점은 이 안에 있어야 합니다.
- 'others'  : 낟알이 아닌 물체(자·판·봉투 조각, 잎) 영상(bool). 어떤 점도 여기 있으면 안 됩니다. 덮개 테·그림자 띠는
              배경으로 찍혀도 되는 곳이라 넣지 않습니다(낟알 점은 'grains' 밖이면 어디든 틀림).
- 'n_grains': 그린 낟알 수.
- 'n_backgrounds': 기대하는 배경색 수(정하지 않으면 None).
- 'expect'  : 'ok'(점을 골라야 함) 또는 'fail'(실패를 알려야 함) 또는 None(어느 쪽이든 정답에 맞으면 됨).
"""

import functools
import math

import cv2
import numpy as np

H0, W0 = 2338, 1653
BROWN = (168, 148, 118)        # 현미
WHITE_RICE = (224, 221, 208)   # 백미
GRAY_PAPER = (59, 68, 73)
MARGIN = (232, 236, 242)       # 흰 여백(스캐너 덮개)
DARK_PAPER = (18, 31, 37)
BLACK_PAPER = (15, 15, 18)
SHADOW = (133, 130, 124)
FRAME = (25, 25, 25)
LEAF = (62, 128, 52)


class Scene:
    def __init__(self, name, bg, k=1.0, seed=0, size=None):
        self.name = name
        self.k = float(k)
        self.h, self.w = size if size is not None else (int(round(H0 * k)), int(round(W0 * k)))
        self.rng = np.random.default_rng(seed)
        self.img = np.empty((self.h, self.w, 3), np.float32)
        self.img[:] = bg
        self.grains = np.zeros((self.h, self.w), np.int32)
        self.others = np.zeros((self.h, self.w), bool)
        self.occ = np.zeros((self.h, self.w), bool)
        self.n = 0

    def box(self, frac):
        """사진 너비·높이에 대한 몫 (위, 아래, 왼쪽, 오른쪽) → px 상자."""
        t, b, l, r = frac
        return int(t * self.h), int(b * self.h), int(l * self.w), int(r * self.w)

    def rect(self, box, color, other=False):
        y0, y1, x0, x1 = box
        self.img[y0:y1, x0:x1] = color
        if other:
            self.others[y0:y1, x0:x1] = True
            self.occ[y0:y1, x0:x1] = True

    def disc(self, cy, cx, r, color):
        m = np.zeros((self.h, self.w), np.uint8)
        cv2.circle(m, (int(cx), int(cy)), int(r), 1, -1)
        m = m.astype(bool)
        self.img[m] = color
        self.others |= m
        self.occ |= m

    def grain(self, cy, cx, a, b, angle, color, gap=4):
        r = int(a + gap + 3)
        y0, y1 = max(0, int(cy) - r), min(self.h, int(cy) + r + 1)
        x0, x1 = max(0, int(cx) - r), min(self.w, int(cx) + r + 1)
        m = np.zeros((y1 - y0, x1 - x0), np.uint8)
        cv2.ellipse(m, (int(round(cx - x0)), int(round(cy - y0))), (int(round(a)), int(round(b))), float(angle),
                    0, 360, 1, -1)
        mb = m.astype(bool)
        if not mb.any():
            return False
        grow = cv2.dilate(m, np.ones((2 * gap + 1, 2 * gap + 1), np.uint8)).astype(bool)
        if (grow & self.occ[y0:y1, x0:x1]).any():
            return False
        self.n += 1
        self.grains[y0:y1, x0:x1][mb] = self.n
        self.occ[y0:y1, x0:x1] |= mb
        pad = np.pad(m, 1)
        dist = cv2.distanceTransform(pad, cv2.DIST_L2, cv2.DIST_MASK_PRECISE)[1:-1, 1:-1]
        shade = 0.88 + 0.12 * np.clip(dist / max(b, 1.0), 0, 1)
        win = self.img[y0:y1, x0:x1]
        win[mb] = np.asarray(color, np.float32)[None, :] * shade[mb][:, None]
        return True

    def scatter(self, n, box, color, tries=60000):
        y0, y1, x0, x1 = box
        a, b = 27 * self.k, 12 * self.k
        placed = 0
        for _ in range(tries):
            if placed >= n:
                break
            cy = self.rng.uniform(y0 + a + 6, y1 - a - 6)
            cx = self.rng.uniform(x0 + a + 6, x1 - a - 6)
            if self.grain(cy, cx, a * self.rng.uniform(0.9, 1.1), b * self.rng.uniform(0.9, 1.1),
                          self.rng.uniform(0, 180), color):
                placed += 1
        assert placed == n, (self.name, placed, n)
        return placed

    def finish(self, n_backgrounds=None, expect=None, noise=4.0, blur=1.0):
        img = cv2.GaussianBlur(self.img, (0, 0), blur)
        img += self.rng.normal(0, noise, img.shape).astype(np.float32)
        rgb = np.clip(np.round(img), 0, 255).astype(np.uint8)
        rgb.setflags(write=False)
        return {"name": self.name, "rgb": rgb, "grains": self.grains, "others": self.others, "n_grains": self.n,
                "n_backgrounds": n_backgrounds, "expect": expect}


PAPER = (0.13, 0.88, 0.12, 0.88)     # 회색 종이(가운데). 둘레는 흰 여백


@functools.lru_cache(maxsize=None)
def gray_margin(n, k=0.5, seed=1, grain=BROWN):
    """회색 종이 + 흰 여백 + 낟알 n 알(종이 위). 가장 흔한 색은 종이, 벗기기로 여백을 더합니다(배경 2)."""
    s = Scene("gray_margin_%d" % n, MARGIN, k, seed + n)
    s.rect(s.box(PAPER), GRAY_PAPER)
    s.scatter(n, s.box(PAPER), grain)
    return s.finish(n_backgrounds=2)


@functools.lru_cache(maxsize=None)
def gray_margin_whiterice(n=80, k=0.5, seed=7):
    """백미 + 회색 종이 + 흰 여백. 백미 색이 여백 색과 가깝습니다."""
    s = Scene("gray_margin_whiterice_%d" % n, MARGIN, k, seed)
    s.rect(s.box(PAPER), GRAY_PAPER)
    s.scatter(n, s.box(PAPER), WHITE_RICE)
    return s.finish(n_backgrounds=2)


@functools.lru_cache(maxsize=None)
def black_paper_margin(n=80, k=0.5, seed=8):
    """검정 종이 + 흰 여백 + 현미."""
    s = Scene("black_paper_margin_%d" % n, MARGIN, k, seed)
    s.rect(s.box(PAPER), BLACK_PAPER)
    s.scatter(n, s.box(PAPER), BROWN)
    return s.finish(n_backgrounds=2)


@functools.lru_cache(maxsize=None)
def dark_paper(n=80, k=0.5, seed=9):
    """짙은 종이만(여백 없음) + 현미. 배경 1."""
    s = Scene("dark_paper_%d" % n, DARK_PAPER, k, seed)
    s.scatter(n, (0, s.h, 0, s.w), BROWN)
    return s.finish(n_backgrounds=1, expect="ok")


@functools.lru_cache(maxsize=None)
def white_paper_darkframe(n=80, k=0.5, seed=13):
    """흰 종이 + 짙은 덮개 테(네 변, 폭 120k px) + 현미. 테와 종이 사이의 중간색 고리가 닫힌 고리가 됩니다."""
    s = Scene("white_paper_darkframe_%d" % n, MARGIN, k, seed)
    f = int(round(120 * k))
    for box in ((0, f, 0, s.w), (s.h - f, s.h, 0, s.w), (0, s.h, 0, f), (0, s.h, s.w - f, s.w)):
        s.rect(box, FRAME)
    s.scatter(n, (f, s.h - f, f, s.w - f), BROWN)
    return s.finish(n_backgrounds=2)


@functools.lru_cache(maxsize=None)
def gray_margin_shadowband(n=80, k=0.5, seed=12):
    """회색 종이 + 흰 여백 + 네 변 그림자 띠(폭 60k px) + 현미. 띠는 사진 테두리에 닿는 닫힌 틀입니다."""
    s = Scene("gray_margin_shadowband_%d" % n, MARGIN, k, seed)
    s.rect(s.box(PAPER), GRAY_PAPER)
    f = int(round(60 * k))
    for box in ((0, f, 0, s.w), (s.h - f, s.h, 0, s.w), (0, s.h, 0, f), (0, s.h, s.w - f, s.w)):
        s.rect(box, SHADOW)
    s.scatter(n, s.box(PAPER), BROWN)
    return s.finish()


@functools.lru_cache(maxsize=None)
def gray_margin_big_objects(n=40, k=0.5, seed=21):
    """회색 종이 + 흰 여백 + 현미 n 알 + 낟알보다 큰 낟알 아닌 물체 다섯(검은 자, 투명한 파란 판, 노란 판, 갈색 봉투 조각 둘).
    봉투 조각 색은 낟알 색에 가깝습니다(낟알보다 어둡고 붉음)."""
    s = Scene("gray_margin_big_objects_%d" % n, MARGIN, k, seed)
    paper = s.box(PAPER)
    s.rect(paper, GRAY_PAPER)
    y0, y1, x0, x1 = paper
    ph, pw = y1 - y0, x1 - x0
    s.rect((y0 + int(0.04 * ph), y0 + int(0.08 * ph), x0 + int(0.05 * pw), x0 + int(0.75 * pw)), (30, 30, 32),
           other=True)                                                            # 자
    s.disc(y0 + 0.25 * ph, x0 + 0.78 * pw, 0.09 * pw, (120, 160, 205))            # 파란 판
    s.disc(y0 + 0.55 * ph, x0 + 0.20 * pw, 0.08 * pw, (215, 190, 60))             # 노란 판
    s.rect((y0 + int(0.80 * ph), y0 + int(0.90 * ph), x0 + int(0.10 * pw), x0 + int(0.40 * pw)), (140, 112, 80),
           other=True)                                                            # 봉투 조각
    s.rect((y0 + int(0.62 * ph), y0 + int(0.70 * ph), x0 + int(0.62 * pw), x0 + int(0.90 * pw)), (150, 118, 84),
           other=True)                                                            # 봉투 조각
    s.scatter(n, paper, BROWN)
    return s.finish(n_backgrounds=2)


@functools.lru_cache(maxsize=None)
def tight_crop_one_grain(seed=31):
    """좁게 자른 사진(150 × 200 px) + 낟알 한 알(사진의 약 34 %). 낟알을 배경으로 벗기거나 후보가 모자라 실패해야 합니다."""
    s = Scene("tight_crop_one_grain", DARK_PAPER, 1.0, seed, size=(150, 200))
    assert s.grain(75, 100, 80, 40, 10, BROWN)
    return s.finish(expect="fail")


@functools.lru_cache(maxsize=None)
def blank(seed=0):
    """한 색 빈 사진(잡음 없음). 임계값을 정할 수 없어 실패해야 합니다."""
    rgb = np.full((300, 400, 3), 30, np.uint8)
    rgb.setflags(write=False)
    return {"name": "blank", "rgb": rgb, "grains": np.zeros((300, 400), np.int32), "others": np.zeros((300, 400), bool),
            "n_grains": 0, "n_backgrounds": None, "expect": "fail"}


@functools.lru_cache(maxsize=None)
def leaf_on_white(k=0.5, seed=20):
    """흰 바탕 위 잎 한 장(사진의 약 30 %)과 갈색 병반. 잎 레시피에는 자동 찍기 단추가 없습니다(화면). 엔진은 예외 없이
    답만 하면 됩니다."""
    s = Scene("leaf_on_white", MARGIN, k, seed)
    m = np.zeros((s.h, s.w), np.uint8)
    cv2.ellipse(m, (s.w // 2, s.h // 2), (int(900 * k), int(420 * k)), 80, 0, 360, 1, -1)
    s.img[m.astype(bool)] = LEAF
    s.others |= m.astype(bool)
    return s.finish()


@functools.lru_cache(maxsize=None)
def one_grain_mixed_patches(k=0.5, seed=41):
    """카메라로 찍은 낟알 한 알 사진 꼴: 파란 바탕 + 큰 낟알 한 알(사진의 약 4 %) + 색이 제각각인 조각 넷(천 주름·그림자·
    반사 따위). 후보는 셋 이상이지만 서로 색이 달라 '닮은 후보'가 모자라므로 실패해야 합니다(지킴 라). 지킴 라가 없으면
    채널별 아래쪽 중앙값 G 가 옅은 녹회색 조각의 색과 같아져 낟알 점이 그 조각에 놓입니다."""
    s = Scene("one_grain_mixed_patches", (35, 148, 142), k, seed)
    assert s.grain(s.h * 0.5, s.w * 0.5, 330 * k, 150 * k, 5, BROWN)
    for (t, b, l, r), color in (((0.15, 0.22, 0.15, 0.30), (5, 43, 18)),
                                ((0.75, 0.82, 0.20, 0.35), (206, 225, 255)),
                                ((0.20, 0.27, 0.65, 0.80), (230, 200, 190)),
                                ((0.72, 0.80, 0.62, 0.78), (158, 184, 155))):
        s.rect(s.box((t, b, l, r)), color, other=True)
    return s.finish(expect="fail")


# ---------------------------------------------------------------------------
# Phase 11 재수정 1차(독립 검증 V11a-P11V-E1·E2): 낟알 아닌 물체가 낟알보다 많은 장면. 규칙 S2 는 후보의 다수 색을 낟알
# 색으로 보므로 이 장면들에서 낟알 점이 낟알 아닌 물체(글자·카드·티끌) 위에 놓입니다(한 사진만 보고는 가를 수 없음).
# 모두 분석의 '사진마다 표본 자동 찍기'는 틀 사진의 낟알 표본색과 대조해 이런 사진을 실패로 돌립니다
# (segment.suggest_template_check). 글자는 뜻 없는 영문·숫자입니다.
# ---------------------------------------------------------------------------
INK = (20, 20, 20)
LABEL_PAPER = (245, 245, 245)
BLACK_RICE = (45, 32, 38)


def _text(s, text, x, y, scale, thick, color):
    m = np.zeros((s.h, s.w), np.uint8)
    cv2.putText(m, text, (int(x), int(y)), cv2.FONT_HERSHEY_SIMPLEX, scale, 1, int(thick), cv2.LINE_8)
    mb = m.astype(bool)
    s.img[mb] = color
    s.others |= mb
    s.occ |= mb


@functools.lru_cache(maxsize=None)
def gray_margin_label(n=5, k=0.5, seed=16):
    """회색 종이 + 흰 여백 + 종이 위 흰 라벨(굵은 검은 글자 두 줄) + 현미 n 알. 글자 조각이 낟알보다 많습니다."""
    s = Scene("gray_margin_label_%d" % n, MARGIN, k, seed + n)
    paper = s.box(PAPER)
    s.rect(paper, GRAY_PAPER)
    y0, y1, x0, x1 = paper
    f = k / 0.5
    s.rect((y0 + int(20 * f), y0 + int(150 * f), x0 + int(20 * f), x0 + int(440 * f)), LABEL_PAPER)
    s.occ[y0 + int(10 * f):y0 + int(160 * f), x0 + int(10 * f):x0 + int(450 * f)] = True
    for row, txt in enumerate(("LOT 2024-A", "TEST 0042")):
        _text(s, txt, x0 + 30 * f, y0 + (75 + row * 60) * f, 1.4 * f, max(1, int(round(9 * f))), INK)
    s.scatter(n, (y0 + int(170 * f), y1, x0, x1), BROWN)
    return s.finish(n_backgrounds=2)


@functools.lru_cache(maxsize=None)
def three_cards(per_card=5, k=0.5, seed=28):
    """흰 스캐너 위 회색 카드 세 장, 카드마다 현미 per_card 알. 카드(낟알이 든 큰 덩어리)가 후보 셋입니다."""
    s = Scene("three_cards_%d" % per_card, MARGIN, k, seed)
    f = k / 0.5
    for (t, l) in ((0.08, 0.1), (0.4, 0.5), (0.7, 0.15)):
        y0, x0 = int(t * s.h), int(l * s.w)
        card = (y0, y0 + int(200 * f), x0, x0 + int(260 * f))
        s.rect(card, GRAY_PAPER)
        s.others[card[0]:card[1], card[2]:card[3]] = True
        s.scatter(per_card, card, BROWN)
    s.others[s.grains > 0] = False
    return s.finish(n_backgrounds=1)


@functools.lru_cache(maxsize=None)
def gray_margin_specks(n=8, n_specks=40, k=0.5, seed=25):
    """회색 종이 + 흰 여백 + 현미 n 알 + 검은 티끌(불규칙한 조각) n_specks 개."""
    s = Scene("gray_margin_specks_%d_%d" % (n, n_specks), MARGIN, k, seed)
    paper = s.box(PAPER)
    s.rect(paper, GRAY_PAPER)
    s.scatter(n, paper, BROWN)
    y0, y1, x0, x1 = paper
    size = 10.0 * k / 0.5
    placed = 0
    for _ in range(n_specks * 200):
        if placed >= n_specks:
            break
        cy = s.rng.uniform(y0 + size * 2, y1 - size * 2)
        cx = s.rng.uniform(x0 + size * 2, x1 - size * 2)
        ang = np.sort(s.rng.uniform(0, 2 * math.pi, 7))
        rad = size * s.rng.uniform(0.4, 1.2, 7)
        pts = np.stack([cx + rad * np.cos(ang), cy + rad * np.sin(ang)], 1)
        m = np.zeros((s.h, s.w), np.uint8)
        cv2.fillPoly(m, [np.round(pts).astype(np.int32)], 1)
        mb = m.astype(bool)
        if (cv2.dilate(m, np.ones((7, 7), np.uint8)).astype(bool) & s.occ).any():
            continue
        s.img[mb] = INK
        s.others |= mb
        s.occ |= mb
        placed += 1
    assert placed == n_specks, (s.name, placed)
    return s.finish(n_backgrounds=2)


@functools.lru_cache(maxsize=None)
def gray_margin_mixed(n_brown=15, n_black=15, k=0.5, seed=5):
    """회색 종이 + 흰 여백 + 현미 n_brown 알 + 흑미 n_black 알(색이 섞인 낟알)."""
    s = Scene("gray_margin_mixed_%d_%d" % (n_brown, n_black), MARGIN, k, seed)
    paper = s.box(PAPER)
    s.rect(paper, GRAY_PAPER)
    s.scatter(n_brown, paper, BROWN)
    first_black = s.n + 1
    s.scatter(n_black, paper, BLACK_RICE)
    out = s.finish(n_backgrounds=2)
    out["first_black"] = first_black
    return out


def all_grain_scenes():
    """계획 v2 P11-B 의 시험 장면(잎·빈 사진 빼고). 회색 종이 + 흰 여백은 3·12·20·30·80 알."""
    out = [gray_margin(n) for n in (3, 12, 20, 30, 80)]
    out += [gray_margin_whiterice(), black_paper_margin(), dark_paper(), white_paper_darkframe(),
            gray_margin_shadowband(), gray_margin_big_objects(), tight_crop_one_grain()]
    return out


def point_problems(scene, result):
    """제안 결과가 장면 정답에 맞는지 봅니다. 돌려주는 값: 문제 글 목록(없으면 []).
    점을 골랐으면 낟알 점은 낟알 안에, 배경 점은 낟알·낟알 아닌 물체 밖에 있어야 합니다. 실패면 점이 없고 까닭이 있어야 합니다."""
    problems = []
    if not result["ok"]:
        if result["points"]:
            problems.append("실패인데 점이 있음")
        if not result["reason"] or not result["reason_code"]:
            problems.append("실패 까닭이 없음")
        if scene["expect"] == "ok":
            problems.append("점을 골라야 하는데 실패(%s)" % result["reason_code"])
        return problems
    if scene["expect"] == "fail":
        problems.append("실패해야 하는데 점을 고름")
    grains = scene["grains"]
    others = scene["others"]
    cats = [p["category"] for p in result["points"]]
    # 재수정 3차(규칙 S3): 색이 다른 낟알이면 낟알 점이 둘·셋(끝에 모임)
    n_grain = cats.count("낟알")
    if not 1 <= n_grain <= 3 or any(c != "배경" for c in cats[:-n_grain]) or any(c != "낟알" for c in cats[-n_grain:]):
        problems.append("점 차례가 배경…, 낟알… 이 아님: %r" % cats)
    for p in result["points"]:
        x, y = p["x"], p["y"]
        if p["category"] == "낟알":
            if grains[y, x] == 0:
                problems.append("낟알 점 (%d, %d) 이 낟알 밖(낟알 아닌 물체: %s)" % (x, y, bool(others[y, x])))
        elif grains[y, x] or others[y, x]:
            problems.append("배경 점 (%d, %d) 이 물체 위" % (x, y))
    if scene["n_backgrounds"] is not None and result["n_backgrounds"] != scene["n_backgrounds"]:
        problems.append("배경 수 %d(기대 %d)" % (result["n_backgrounds"], scene["n_backgrounds"]))
    return problems


def floor2(x):
    """유효숫자 두 자리로 내림(시험 안의 기대값 계산. 구현을 쓰지 않음)."""
    if x <= 0:
        return 0.0
    e = math.floor(math.log10(x)) - 1
    return math.floor(round(x / 10 ** e, 9)) * 10 ** e


# ---------------------------------------------------------------------------
# Phase 11 재수정 2차(독립 검증 R11-1-N1·V11c-P11V-04): 틀 사진의 바탕이 흰 스캐너 덮개나 파란 종이일 때와, 낟알 없이
# 라벨만 찍힌 짙은 종이 사진. 재수정 1차의 틀 대조('a ≥ T 이고 b < a')는 틀 배경이 글자·티끌·카드 색에 가까울 때만 갈랐고,
# 흰·파란 바탕 틀에서는 글자·티끌·카드·흑미가 틀 배경보다 틀 낟알에 더 가까워(b ≥ a) 가르지 못했습니다.
# ---------------------------------------------------------------------------
BLUE_PAPER = (40, 70, 150)
LIGHT_LABEL = (215, 220, 222)      # 옅은 회백색 라벨 종이(흰 여백 색에 가까움)
WHOLE = (0.05, 0.95, 0.05, 0.95)   # 흰 스캐너 바탕 장면에서 물체를 놓는 곳


def _specks(s, box, n_specks, size):
    """검은 티끌(불규칙한 일곱 모 조각) n_specks 개를 box 안에 놓습니다(gray_margin_specks 와 같은 꼴)."""
    y0, y1, x0, x1 = box
    placed = 0
    for _ in range(n_specks * 200):
        if placed >= n_specks:
            break
        cy = s.rng.uniform(y0 + size * 2, y1 - size * 2)
        cx = s.rng.uniform(x0 + size * 2, x1 - size * 2)
        ang = np.sort(s.rng.uniform(0, 2 * math.pi, 7))
        rad = size * s.rng.uniform(0.4, 1.2, 7)
        pts = np.stack([cx + rad * np.cos(ang), cy + rad * np.sin(ang)], 1)
        m = np.zeros((s.h, s.w), np.uint8)
        cv2.fillPoly(m, [np.round(pts).astype(np.int32)], 1)
        mb = m.astype(bool)
        if (cv2.dilate(m, np.ones((7, 7), np.uint8)).astype(bool) & s.occ).any():
            continue
        s.img[mb] = INK
        s.others |= mb
        s.occ |= mb
        placed += 1
    assert placed == n_specks, (s.name, placed)


@functools.lru_cache(maxsize=None)
def white_scan(n, k=0.5, seed=61, grain=BROWN):
    """흰 스캐너 바탕(종이 없음) + 낟알 n 알. 배경 1."""
    s = Scene("white_scan_%d" % n, MARGIN, k, seed + n)
    s.scatter(n, s.box(WHOLE), grain)
    return s.finish(n_backgrounds=1)


@functools.lru_cache(maxsize=None)
def blue_paper_margin(n, k=0.5, seed=71):
    """파란 종이 + 흰 여백 + 현미 n 알(종이 위)."""
    s = Scene("blue_paper_margin_%d" % n, MARGIN, k, seed + n)
    s.rect(s.box(PAPER), BLUE_PAPER)
    s.scatter(n, s.box(PAPER), BROWN)
    return s.finish(n_backgrounds=2)


@functools.lru_cache(maxsize=None)
def white_scan_label(n=5, k=0.5, seed=81):
    """흰 스캐너 바탕에 바로 쓴 굵은 검은 글자 두 줄 + 현미 n 알. 글자 조각이 낟알보다 많습니다."""
    s = Scene("white_scan_label_%d" % n, MARGIN, k, seed + n)
    f = k / 0.5
    y0, x0 = int(0.06 * s.h), int(0.06 * s.w)
    for row, txt in enumerate(("LOT 2024-A", "TEST 0042")):
        _text(s, txt, x0 + 10 * f, y0 + (55 + row * 60) * f, 1.4 * f, max(1, int(round(9 * f))), INK)
    s.occ[:y0 + int(150 * f), :] = True
    s.scatter(n, (y0 + int(160 * f), int(0.95 * s.h), int(0.05 * s.w), int(0.95 * s.w)), BROWN)
    return s.finish(n_backgrounds=1)


@functools.lru_cache(maxsize=None)
def white_scan_specks(n=8, n_specks=40, k=0.5, seed=91):
    """흰 스캐너 바탕 + 현미 n 알 + 검은 티끌 n_specks 개."""
    s = Scene("white_scan_specks_%d_%d" % (n, n_specks), MARGIN, k, seed)
    s.scatter(n, s.box(WHOLE), BROWN)
    _specks(s, s.box(WHOLE), n_specks, 10.0 * k / 0.5)
    return s.finish(n_backgrounds=1)


@functools.lru_cache(maxsize=None)
def white_scan_mixed(n_brown=15, n_black=15, k=0.5, seed=95):
    """흰 스캐너 바탕 + 현미 n_brown 알 + 흑미 n_black 알."""
    s = Scene("white_scan_mixed_%d_%d" % (n_brown, n_black), MARGIN, k, seed)
    s.scatter(n_brown, s.box(WHOLE), BROWN)
    first_black = s.n + 1
    s.scatter(n_black, s.box(WHOLE), BLACK_RICE)
    out = s.finish(n_backgrounds=1)
    out["first_black"] = first_black
    return out


@functools.lru_cache(maxsize=None)
def dark_paper_labels(n_labels=4, k=0.5, seed=99):
    """낟알이 없는 짙은 종이 사진: 옅은 회백색 라벨 n_labels 장(라벨마다 검은 글자 한 줄). 낟알 점이 라벨 위에 놓이고,
    그 색이 짙은 종이에서 멀어 이 사진의 임계값 T 가 커서 'a ≥ T' 로는 가르지 못합니다. 라벨 색은 흰 여백에 가깝습니다."""
    s = Scene("dark_paper_labels_%d" % n_labels, DARK_PAPER, k, seed)
    f = k / 0.5
    for i in range(n_labels):
        y0 = int((0.08 + 0.22 * i) * s.h)
        x0 = int((0.12 if i % 2 == 0 else 0.40) * s.w)
        box = (y0, y0 + int(150 * f), x0, x0 + int(380 * f))
        s.rect(box, LIGHT_LABEL, other=True)
        _text(s, "NO %d" % (i + 1), x0 + 30 * f, y0 + 95 * f, 1.6 * f, max(1, int(round(7 * f))), INK)
    return s.finish(n_backgrounds=1)


# ---------------------------------------------------------------------------
# Phase 11 재수정 3차(독립 검증 V11a-P11V-E1·E2 의 남은 경우): 겉겨 조각이 낟알보다 많은 장면, 색이 둘인 낟알(한 색이 종이·
# 여백 색에 가까워 첫 임계값 아래), 낟알 없이 라벨만 있는 회색 종이 장면. 글자는 뜻 없는 영문·숫자입니다.
# ---------------------------------------------------------------------------
HULL = (196, 170, 112)       # 겉겨 조각 색(낟알보다 노랗고 밝음)
RED_RICE = (150, 70, 55)     # 적미


def _pieces(s, box, n_pieces, size, color):
    """불규칙한 일곱 모 조각 n_pieces 개를 box 안에 놓습니다(_specks 와 같은 꼴, 색만 다름)."""
    y0, y1, x0, x1 = box
    placed = 0
    for _ in range(n_pieces * 200):
        if placed >= n_pieces:
            break
        cy = s.rng.uniform(y0 + size * 2, y1 - size * 2)
        cx = s.rng.uniform(x0 + size * 2, x1 - size * 2)
        ang = np.sort(s.rng.uniform(0, 2 * math.pi, 7))
        rad = size * s.rng.uniform(0.4, 1.2, 7)
        pts = np.stack([cx + rad * np.cos(ang), cy + rad * np.sin(ang)], 1)
        m = np.zeros((s.h, s.w), np.uint8)
        cv2.fillPoly(m, [np.round(pts).astype(np.int32)], 1)
        mb = m.astype(bool)
        if (cv2.dilate(m, np.ones((7, 7), np.uint8)).astype(bool) & s.occ).any():
            continue
        s.img[mb] = color
        s.others |= mb
        s.occ |= mb
        placed += 1
    assert placed == n_pieces, (s.name, placed)


@functools.lru_cache(maxsize=None)
def gray_margin_chaff(n=8, n_chaff=30, k=0.5, seed=24):
    """회색 종이 + 흰 여백 + 현미 n 알 + 겉겨 조각(불규칙한 조각, 낟알보다 작음) n_chaff 개."""
    s = Scene("gray_margin_chaff_%d_%d" % (n, n_chaff), MARGIN, k, seed)
    paper = s.box(PAPER)
    s.rect(paper, GRAY_PAPER)
    s.scatter(n, paper, BROWN)
    _pieces(s, paper, n_chaff, 12.0 * k / 0.5, HULL)
    return s.finish(n_backgrounds=2)


@functools.lru_cache(maxsize=None)
def gray_margin_two_colors(n_a=40, n_b=40, color_a=BROWN, color_b=WHITE_RICE, k=0.5, seed=53):
    """회색 종이 + 흰 여백 + 색이 다른 낟알 두 무리(color_a n_a 알, color_b n_b 알). 백미(WHITE_RICE)는 흰 여백 색에
    가까워(ΔE 약 10) 첫 임계값 아래에 듭니다. 'first_b' 는 color_b 낟알의 첫 번호입니다."""
    s = Scene("gray_margin_two_colors_%d_%d" % (n_a, n_b), MARGIN, k, seed)
    paper = s.box(PAPER)
    s.rect(paper, GRAY_PAPER)
    s.scatter(n_a, paper, color_a)
    first_b = s.n + 1
    s.scatter(n_b, paper, color_b)
    out = s.finish(n_backgrounds=2)
    out["first_b"] = first_b
    return out


@functools.lru_cache(maxsize=None)
def gray_margin_label_only(k=0.5, seed=17):
    """낟알 없는 회색 종이 사진: 흰 라벨(굵은 검은 글자 두 줄) 하나. 낟알로 볼 물체가 없으므로 실패해야 합니다."""
    s = Scene("gray_margin_label_only", MARGIN, k, seed)
    paper = s.box(PAPER)
    s.rect(paper, GRAY_PAPER)
    y0, y1, x0, x1 = paper
    f = k / 0.5
    s.rect((y0 + int(20 * f), y0 + int(150 * f), x0 + int(20 * f), x0 + int(440 * f)), LABEL_PAPER, other=True)
    for row, txt in enumerate(("LOT 2024-A", "TEST 0042")):
        _text(s, txt, x0 + 30 * f, y0 + (75 + row * 60) * f, 1.4 * f, max(1, int(round(9 * f))), INK)
    return s.finish(n_backgrounds=2, expect="fail")


@functools.lru_cache(maxsize=None)
def dark_paper_bright(n=40, factor=1.3, k=0.5, seed=9):
    """짙은 종이 + 현미 n 알을 회색 종이 사진보다 밝게(색 × factor) 찍은 틀 꼴(스캐너 노출 차이). 낟알 색이 회색 종이
    사진의 낟알 색과 이 사진들의 임계값 T 이상 다르지만, 짙은 종이 틀의 임계값 T' 보다는 가깝습니다."""
    s = Scene("dark_paper_bright", DARK_PAPER, k, seed)
    s.scatter(n, s.box(PAPER), tuple(min(255.0, c * factor) for c in BROWN))
    return s.finish(n_backgrounds=1)


# ---------------------------------------------------------------------------
# 재수정 3.1(독립 검증 V3a-R11-3-E1~E6·V3b-F1): 두 색 낟알, 표시 스티커, 막대 무늬 라벨, 적미·분상질 섞임.
# 실제 크기(k = 1.0)로 그립니다. 반점·눈은 반 크기에서는 속(경계에서 3 px 넘게 안쪽)이 없어 '품은 조각'이 되지 않습니다.
# ---------------------------------------------------------------------------

EYE = (35, 28, 30)            # 반점·콩 눈(짙은 무늬)
CREAM = (226, 212, 182)       # 크림색 콩
CHALKY = (222, 216, 200)      # 분상질(뽀얀) 낟알
SKY = (60, 110, 200)          # 파란 표시 스티커
BAR_INK = (22, 22, 26)        # 막대 무늬 잉크
DARK_RED = (120, 55, 45)      # 짙은 적미


def _patterned(s, n, box, color, spot, frac, where, a, b, tries=60000):
    """낟알 n 알마다 다른 색 무늬 하나(타원, 반지름 frac × 0.8 × 장축·frac × 단축). where 'center'(가운데) 또는
    'side'(장축 방향 한쪽 끝 쪽). 무늬는 낟알 안에만 칠합니다(낟알 번호는 그대로: 무늬도 그 낟알)."""
    y0, y1, x0, x1 = box
    placed = 0
    for _ in range(tries):
        if placed >= n:
            break
        aa, bb = a * s.rng.uniform(0.9, 1.1), b * s.rng.uniform(0.9, 1.1)
        cy, cx = s.rng.uniform(y0 + aa + 6, y1 - aa - 6), s.rng.uniform(x0 + aa + 6, x1 - aa - 6)
        ang = s.rng.uniform(0, 180)
        if not s.grain(cy, cx, aa, bb, ang, color):
            continue
        placed += 1
        th = math.radians(ang)
        px, py = (cx, cy) if where == "center" else (cx + 0.45 * aa * math.cos(th), cy + 0.45 * aa * math.sin(th))
        m = np.zeros((s.h, s.w), np.uint8)
        cv2.ellipse(m, (int(round(px)), int(round(py))), (max(2, int(aa * frac * 0.8)), max(2, int(bb * frac))), ang,
                    0, 360, 1, -1)
        s.img[m.astype(bool) & (s.grains == s.n)] = spot
    assert placed == n, (s.name, placed, n)
    return placed


@functools.lru_cache(maxsize=None)
def gray_margin_spotted(n_spotted=30, n_plain=0, frac=0.55, seed=741):
    """회색 종이 + 가운데에 짙은 반점이 있는 현미(반점미) n_spotted 알 + 반점 없는 현미 n_plain 알. 낟알마다 다른 색
    조각을 하나 품습니다(판으로 벗기면 낟알이 배경이 됨)."""
    s = Scene("gray_margin_spotted_%d_%d" % (n_spotted, n_plain), MARGIN, 1.0, seed)
    s.rect(s.box(PAPER), GRAY_PAPER)
    _patterned(s, n_spotted, s.box(PAPER), BROWN, EYE, frac, "center", 27, 12)
    if n_plain:
        s.scatter(n_plain, s.box(PAPER), BROWN)
    return s.finish(n_backgrounds=2)


@functools.lru_cache(maxsize=None)
def eyed_beans(n=30, frac=0.7, paper=True, seed=731):
    """크림색 콩(장축 30, 단축 22 px) n 알, 한쪽 끝에 짙은 눈. paper 가 참이면 회색 종이 + 흰 여백, 거짓이면 흰 바탕만
    (콩 바탕색이 흰 바탕에 가까워 눈만 첫 임계값 위에 뜸)."""
    s = Scene("eyed_beans_%d_%.2f_%s" % (n, frac, "paper" if paper else "white"), MARGIN, 1.0, seed)
    box = s.box(PAPER) if paper else (100, s.h - 100, 100, s.w - 100)
    if paper:
        s.rect(box, GRAY_PAPER)
    _patterned(s, n, box, CREAM, EYE, frac, "side", 30, 22)
    return s.finish(n_backgrounds=2 if paper else 1)


@functools.lru_cache(maxsize=None)
def gray_margin_discs(n=20, n_discs=4, color=SKY, seed=763):
    """회색 종이 + 둥근 표시 스티커(지름 60 px) n_discs 장 + 현미 n 알. 스티커는 낟알과 길이가 비슷하나 폭이 두 배 넘음."""
    s = Scene("gray_margin_discs_%d_%d" % (n, n_discs), MARGIN, 1.0, seed)
    y0, y1, x0, x1 = s.box(PAPER)
    s.rect((y0, y1, x0, x1), GRAY_PAPER)
    for i in range(n_discs):
        s.disc(y0 + 120 + i * 140, x1 - 140, 30, color)
    s.scatter(n, (y0, y1, x0, x1 - 220), BROWN)
    return s.finish(n_backgrounds=2)


@functools.lru_cache(maxsize=None)
def gray_margin_bars(n=10, n_bars=20, seed=610):
    """회색 종이 + 흰 라벨 위 검은 막대 무늬(바코드 꼴, 높이 130 px, 폭 4~14 px) n_bars 줄 + 현미 n 알. 막대는 길고 가늘어
    낟알과 크기를 견줄 수 없습니다. 막대가 낟알보다 많으면 첫 무리가 막대가 됩니다(점 없이 빠지는 낟알 무리)."""
    s = Scene("gray_margin_bars_%d_%d" % (n, n_bars), MARGIN, 1.0, seed)
    y0, y1, x0, x1 = s.box(PAPER)
    s.rect((y0, y1, x0, x1), GRAY_PAPER)
    rng = np.random.default_rng(seed)
    widths, gaps = rng.integers(4, 15, n_bars), rng.integers(4, 12, n_bars)
    top, left = y0 + 70, x0 + 60
    total = int(widths.sum() + gaps.sum()) + 60
    s.rect((top - 30, top + 160, left - 30, left + total), LABEL_PAPER)
    s.occ[top - 40:top + 170, left - 40:left + total + 10] = True
    x = left
    for w_, g_ in zip(widths, gaps):
        s.rect((top, top + 130, x, x + int(w_)), BAR_INK, other=True)
        x += int(w_) + int(g_)
    s.scatter(n, (top + 210, y1, x0, x1), BROWN)
    return s.finish(n_backgrounds=2)


# ---------------------------------------------------------------------------
# 재수정 3.2(독립 재확인 R113-N1~N3): 한쪽에 그림자가 붙은 낟알, 작은 반점이 여럿인 낟알·점이 여럿인 콩, 흰 바탕의 막대
# 무늬 라벨. 실제 크기(k = 1.0)로 그립니다.
# ---------------------------------------------------------------------------
SHADE_LIGHT = (196, 200, 206)     # 흰 바탕 위 옅은 그림자
SHADE_MID = (176, 180, 186)       # 흰 바탕 위 중간 그림자
SHADE_GRAY = (38, 44, 48)         # 회색 종이 위 그림자


def _shadowed(s, n, box, color, shade, d, a=27.0, b=12.0, tries=80000, angle=None):
    """낟알 n 알마다 오른쪽 아래로 (d, d) px 옮긴 같은 타원 꼴의 그림자(낟알 밖만 칠함). 그림자는 배경입니다('grains'·
    'others' 어디에도 넣지 않음. 낟알 점·물체가 여기 놓이면 틀림). angle 을 주면 낟알 장축 각도를 angle ± 10° 로 둡니다
    (재수정 5차. None 이면 예전처럼 0~180° 무작위이고 난수 차례도 같음)."""
    y0, y1, x0, x1 = box
    placed = 0
    for _ in range(tries):
        if placed >= n:
            break
        aa, bb = a * s.rng.uniform(0.9, 1.1), b * s.rng.uniform(0.9, 1.1)
        cy, cx = s.rng.uniform(y0 + aa + d + 8, y1 - aa - d - 8), s.rng.uniform(x0 + aa + d + 8, x1 - aa - d - 8)
        ang = s.rng.uniform(0, 180) if angle is None else angle + s.rng.uniform(-10, 10)
        r = int(aa + d + 8)
        yy0, xx0 = max(0, int(cy) - r), max(0, int(cx) - r)
        win = (slice(yy0, int(cy) + r + 1), slice(xx0, int(cx) + r + 1))
        m = np.zeros(s.occ[win].shape, np.uint8)
        c = (int(round(cx - xx0)), int(round(cy - yy0)))
        cv2.ellipse(m, c, (int(round(aa)), int(round(bb))), float(ang), 0, 360, 1, -1)
        sm = np.zeros_like(m)
        cv2.ellipse(sm, (c[0] + d, c[1] + d), (int(round(aa)), int(round(bb))), float(ang), 0, 360, 1, -1)
        both = (m | sm).astype(np.uint8)
        if (cv2.dilate(both, np.ones((9, 9), np.uint8)).astype(bool) & s.occ[win]).any():
            continue
        if not s.grain(cy, cx, aa, bb, ang, color):
            continue
        shadow = sm.astype(bool) & ~m.astype(bool)
        s.img[win][shadow] = shade
        s.occ[win] |= both.astype(bool)
        placed += 1
    assert placed == n, (s.name, placed, n)
    return placed


@functools.lru_cache(maxsize=None)
def white_shadowed(n=40, shade=SHADE_LIGHT, d=8, seed=1401, angle=None):
    """흰 바탕 + 현미 n 알, 낟알마다 오른쪽 아래로 d px 옮긴 그림자(색 shade). 그림자는 낟알과 맞닿은 다른 색 무리로
    다시 찾기에 뜨지만 낟알 밖이라 낟알이 아닙니다. angle(재수정 5차)을 주면 낟알 장축이 angle ± 10° 입니다(135 면
    그림자가 낟알 긴 옆을 따라 붙어 낟알만큼 길고, 45 면 낟알 끝 너머에 붙음)."""
    s = Scene("white_shadowed_%d_%s_%d%s" % (n, "-".join(map(str, shade)), d, "" if angle is None else "_a%d" % angle),
              MARGIN, 1.0, seed + d)
    s.occ[:] = False
    _shadowed(s, n, (100, s.h - 100, 100, s.w - 100), BROWN, shade, d, angle=angle)
    return s.finish(n_backgrounds=1)


@functools.lru_cache(maxsize=None)
def gray_shadowed(n=40, shade=SHADE_GRAY, d=8, seed=1501):
    """회색 종이 + 흰 여백 + 현미 n 알, 낟알마다 오른쪽 아래로 d px 옮긴 짙은 그림자."""
    s = Scene("gray_shadowed_%d_%d" % (n, d), MARGIN, 1.0, seed + d)
    s.rect(s.box(PAPER), GRAY_PAPER)
    _shadowed(s, n, s.box(PAPER), BROWN, shade, d)
    return s.finish(n_backgrounds=2)


def _multi_spotted(s, n, box, color, spot, k_spots, rad, a, b, tries=80000):
    """낟알 n 알마다 지름 2·rad px 짙은 점 k_spots 개(낟알 안, 서로 떨어짐). 점 하나하나는 '품은 조각' 기준 크기보다 작아
    조각으로 세지 않습니다. 점도 그 낟알입니다(낟알 번호 그대로)."""
    y0, y1, x0, x1 = box
    placed = 0
    for _ in range(tries):
        if placed >= n:
            break
        aa, bb = a * s.rng.uniform(0.9, 1.1), b * s.rng.uniform(0.9, 1.1)
        cy, cx = s.rng.uniform(y0 + aa + 6, y1 - aa - 6), s.rng.uniform(x0 + aa + 6, x1 - aa - 6)
        ang = s.rng.uniform(0, 180)
        if not s.grain(cy, cx, aa, bb, ang, color):
            continue
        placed += 1
        th = math.radians(ang)
        r = int(aa + 4)
        wy0, wx0 = max(0, int(cy) - r), max(0, int(cx) - r)
        win = (slice(wy0, int(cy) + r + 1), slice(wx0, int(cx) + r + 1))
        pm = np.zeros(s.grains[win].shape, np.uint8)
        put = 0
        for _t in range(400):
            if put >= k_spots:
                break
            u, v = s.rng.uniform(-0.6, 0.6), s.rng.uniform(-0.45, 0.45)
            px = cx + u * aa * math.cos(th) - v * bb * math.sin(th) - wx0
            py = cy + u * aa * math.sin(th) + v * bb * math.cos(th) - wy0
            tmp = np.zeros_like(pm)
            cv2.circle(tmp, (int(round(px)), int(round(py))), int(rad) + 3, 1, -1)
            if (tmp.astype(bool) & pm.astype(bool)).any():
                continue
            cv2.circle(pm, (int(round(px)), int(round(py))), int(rad), 1, -1)
            put += 1
        s.img[win][pm.astype(bool) & (s.grains[win] == s.n)] = spot
    assert placed == n, (s.name, placed, n)
    return placed


@functools.lru_cache(maxsize=None)
def gray_margin_multi_spotted(n=30, k_spots=2, rad=5, seed=1101):
    """회색 종이 + 흰 여백 + 작은 짙은 점이 k_spots 개인 현미 n 알."""
    s = Scene("gray_margin_multi_spotted_%d_%d_%d" % (n, k_spots, rad), MARGIN, 1.0, seed + k_spots)
    s.rect(s.box(PAPER), GRAY_PAPER)
    _multi_spotted(s, n, s.box(PAPER), BROWN, EYE, k_spots, rad, 27, 12)
    return s.finish(n_backgrounds=2)


@functools.lru_cache(maxsize=None)
def speckled_beans(n=30, k_spots=6, rad=5, seed=1301):
    """회색 종이 + 흰 여백 + 작은 짙은 점이 k_spots 개인 크림색 콩(장축 30, 단축 22 px) n 알."""
    s = Scene("speckled_beans_%d_%d" % (n, k_spots), MARGIN, 1.0, seed + k_spots)
    s.rect(s.box(PAPER), GRAY_PAPER)
    _multi_spotted(s, n, s.box(PAPER), CREAM, EYE, k_spots, rad, 30, 22)
    return s.finish(n_backgrounds=2)


@functools.lru_cache(maxsize=None)
def white_scan_bars(n=10, n_bars=20, seed=652):
    """흰 스캐너 바탕 + 흰 라벨 위 검은 막대 무늬(gray_margin_bars 와 같은 꼴) + 현미 n 알. 막대가 낟알보다 많아 규칙의
    첫 무리가 막대가 됩니다. 흰 바탕이라 막대 색은 배경보다 현미 색에 가깝습니다(손 표본으로 분류하면 낟알 쪽)."""
    s = Scene("white_scan_bars_%d_%d" % (n, n_bars), MARGIN, 1.0, seed)
    rng = np.random.default_rng(seed)
    widths, gaps = rng.integers(4, 15, n_bars), rng.integers(4, 12, n_bars)
    top, left = 120, 200
    total = int(widths.sum() + gaps.sum()) + 60
    s.rect((top - 30, top + 160, left - 30, left + total), LABEL_PAPER)
    s.occ[top - 40:top + 170, left - 40:left + total + 10] = True
    x = left
    for w_, g_ in zip(widths, gaps):
        s.rect((top, top + 130, x, x + int(w_)), BAR_INK, other=True)
        x += int(w_) + int(g_)
    s.scatter(n, (top + 280, s.h - 100, 100, s.w - 100), BROWN)
    return s.finish(n_backgrounds=1)


def _scatter_shape(s, n, box, color, a, b):
    """장축 반지름 a, 단축 반지름 b(px, ±10 %)인 낟알 n 알을 흩뿌립니다."""
    y0, y1, x0, x1 = box
    placed = 0
    for _ in range(60000):
        if placed >= n:
            break
        cy, cx = s.rng.uniform(y0 + a + 6, y1 - a - 6), s.rng.uniform(x0 + a + 6, x1 - a - 6)
        if s.grain(cy, cx, a * s.rng.uniform(0.9, 1.1), b * s.rng.uniform(0.9, 1.1), s.rng.uniform(0, 180), color):
            placed += 1
    assert placed == n, (s.name, placed, n)


@functools.lru_cache(maxsize=None)
def gray_margin_two_shapes(n_a=60, n_b=20, color_b=BLACK_RICE, seed=1601):
    """회색 종이 + 흰 여백 + 가는 현미 n_a 알(장축 반지름 27, 단축 9 px)과 둥근 color_b 낟알 n_b 알(장축 17, 단축 13 px).
    두 무리는 평균 폭이 25 % 넘게 달라 크기를 견줄 만하지 않습니다(R113-N4). 'first_b' 는 둥근 낟알의 첫 번호입니다.
    흑미는 현미 표본으로 배경에 들고, 적미(RED_RICE)는 현미 표본으로도 낟알에 듭니다(가장자리는 배경)."""
    s = Scene("gray_margin_two_shapes_%d_%d_%s" % (n_a, n_b, "_".join(map(str, color_b))), MARGIN, 1.0, seed)
    paper = s.box(PAPER)
    s.rect(paper, GRAY_PAPER)
    _scatter_shape(s, n_a, paper, BROWN, 27, 9)
    first_b = s.n + 1
    _scatter_shape(s, n_b, paper, color_b, 17, 13)
    out = s.finish(n_backgrounds=2)
    out["first_b"] = first_b
    return out


@functools.lru_cache(maxsize=None)
def gray_margin_pecky_pair(n=30, frac=0.6, seed=1701):
    """회색 종이 + 흰 여백 + 짙은 반점이 장축 위(가운데에서 ±0.5 × 장축 반지름)에 둘 있는 현미 n 알. 반점은 반지름
    (0.5 × frac × 장축, frac × 단축)의 타원이라 frac 0.6 이면 하나하나가 '품은 조각' 기준보다 커서 낟알이 판(품은 후보)으로
    보입니다(R113-N3). 반점도 그 낟알입니다."""
    s = Scene("gray_margin_pecky_pair_%d_%.1f" % (n, frac), MARGIN, 1.0, seed)
    paper = s.box(PAPER)
    s.rect(paper, GRAY_PAPER)
    y0, y1, x0, x1 = paper
    placed = 0
    for _ in range(60000):
        if placed >= n:
            break
        aa, bb = 27 * s.rng.uniform(0.9, 1.1), 12 * s.rng.uniform(0.9, 1.1)
        cy, cx = s.rng.uniform(y0 + aa + 6, y1 - aa - 6), s.rng.uniform(x0 + aa + 6, x1 - aa - 6)
        ang = s.rng.uniform(0, 180)
        if not s.grain(cy, cx, aa, bb, ang, BROWN):
            continue
        placed += 1
        th = math.radians(ang)
        r = int(aa + 4)
        wy0, wx0 = max(0, int(cy) - r), max(0, int(cx) - r)
        win = (slice(wy0, int(cy) + r + 1), slice(wx0, int(cx) + r + 1))
        pm = np.zeros(s.grains[win].shape, np.uint8)
        for sg in (-1, 1):
            px, py = cx + sg * 0.5 * aa * math.cos(th) - wx0, cy + sg * 0.5 * aa * math.sin(th) - wy0
            cv2.ellipse(pm, (int(round(px)), int(round(py))), (max(2, int(aa * frac * 0.5)), max(2, int(bb * frac))),
                        ang, 0, 360, 1, -1)
        s.img[win][pm.astype(bool) & (s.grains[win] == s.n)] = EYE
    assert placed == n, (s.name, placed, n)
    return s.finish(n_backgrounds=2)


# ---------------------------------------------------------------------------
# 재수정 5차(독립 재확인 R1132-N1): 붙었으나 한 물체 안이 아닌 다른 색 무리 가운데 그림자가 아닌 것. 색이 다른 두 품종
# 낟알이 몇 px 사이로 나란히 놓인 사진과 한쪽 끝이 짙은 낟알. 실제 크기(k = 1.0)로 그립니다.
# ---------------------------------------------------------------------------
DARK_TIP = (62, 42, 34)        # 낟알 끝의 짙은 갈색(까락 밑·배 쪽 끝이 짙은 낟알)
WHITE_TIP = (236, 234, 226)    # 낟알 끝의 흰 분상질


@functools.lru_cache(maxsize=None)
def gray_margin_near_pairs(n_pairs=30, gap=3, color_b=BLACK_RICE, seed=1801):
    """회색 종이 + 흰 여백 + 현미와 color_b 낟알 쌍 n_pairs 개. 두 낟알은 같은 방향으로 나란히, 가장자리 사이가 gap px 입니다
    (3 px 안이면 '붙음'). 둘째 낟알은 첫 낟알의 볼록 껍질 밖이라 '한 물체 안' 이 아닙니다. 'b_ids' 는 color_b 낟알 번호."""
    s = Scene("gray_margin_near_pairs_%d_%d_%s" % (n_pairs, gap, "_".join(map(str, color_b))), MARGIN, 1.0, seed + gap)
    paper = s.box(PAPER)
    s.rect(paper, GRAY_PAPER)
    y0, y1, x0, x1 = paper
    b_ids = []
    placed = 0
    for _ in range(40000):
        if placed >= n_pairs:
            break
        aa, bb = 27 * s.rng.uniform(0.95, 1.05), 12 * s.rng.uniform(0.95, 1.05)
        cy, cx = s.rng.uniform(y0 + aa + 40, y1 - aa - 40), s.rng.uniform(x0 + aa + 40, x1 - aa - 40)
        ang = s.rng.uniform(0, 180)
        th = math.radians(ang + 90)
        off = 2 * bb + gap
        cy2, cx2 = cy + off * math.sin(th), cx + off * math.cos(th)
        m = np.zeros((s.h, s.w), np.uint8)
        for yy, xx in ((cy, cx), (cy2, cx2)):
            cv2.ellipse(m, (int(round(xx)), int(round(yy))), (int(aa) + 6, int(bb) + 6), ang, 0, 360, 1, -1)
        if (m.astype(bool) & s.occ).any():
            continue
        # 두 타원이 겹치지 않는지(Scene.grain 과 같은 반올림으로 그려 봄). gap 이 작으면 반올림으로 한 픽셀 겹칠 수 있음
        e1, e2 = np.zeros((s.h, s.w), np.uint8), np.zeros((s.h, s.w), np.uint8)
        for e, (yy, xx) in ((e1, (cy, cx)), (e2, (cy2, cx2))):
            cv2.ellipse(e, (int(round(xx)), int(round(yy))), (int(round(aa)), int(round(bb))), float(ang), 0, 360, 1, -1)
        if (e1 & e2).any():
            continue
        if not s.grain(cy, cx, aa, bb, ang, BROWN, gap=0):
            continue
        assert s.grain(cy2, cx2, aa, bb, ang, color_b, gap=0)
        b_ids.append(s.n)
        s.occ |= m.astype(bool)
        placed += 1
    assert placed == n_pairs, (s.name, placed, n_pairs)
    out = s.finish(n_backgrounds=2)
    out["b_ids"] = b_ids
    return out


@functools.lru_cache(maxsize=None)
def gray_margin_tipped(n=30, frac=0.3, tip=DARK_TIP, seed=1901):
    """회색 종이 + 흰 여백 + 장축 한쪽 끝 frac(길이의 몫)이 tip 색인 현미 n 알. 끝도 그 낟알입니다(낟알 번호 그대로).
    끝 부분은 낟알 몸통(현미 색 부분)의 볼록 껍질 밖에 붙어 있어 '한 물체 안' 이 아닙니다."""
    s = Scene("gray_margin_tipped_%d_%.1f_%s" % (n, frac, "_".join(map(str, tip))), MARGIN, 1.0, seed + int(frac * 10))
    paper = s.box(PAPER)
    s.rect(paper, GRAY_PAPER)
    y0, y1, x0, x1 = paper
    placed = 0
    for _ in range(80000):
        if placed >= n:
            break
        aa, bb = 27 * s.rng.uniform(0.9, 1.1), 12 * s.rng.uniform(0.9, 1.1)
        cy, cx = s.rng.uniform(y0 + aa + 6, y1 - aa - 6), s.rng.uniform(x0 + aa + 6, x1 - aa - 6)
        ang = s.rng.uniform(0, 180)
        if not s.grain(cy, cx, aa, bb, ang, BROWN):
            continue
        placed += 1
        th = math.radians(ang)
        ys, xs = np.nonzero(s.grains == s.n)
        u = (xs - cx) * math.cos(th) + (ys - cy) * math.sin(th)
        sel = u > aa * (1 - 2 * frac)
        s.img[ys[sel], xs[sel]] = tip
    assert placed == n, (s.name, placed, n)
    return s.finish(n_backgrounds=2)


# ---------------------------------------------------------------------------
# 재수정 5차 뒤 공개 전 점검(F15): 다시 찾기가 두 번 도는 사진에서 첫 번에 찾고 점을 더하지 않은 무리를 둘째 번이 다시
# 찾는 장면. 실제 크기(k = 1.0)로 그립니다.
# ---------------------------------------------------------------------------
GRAY_DISC = (86, 94, 100)      # 회색 종이보다 조금 밝은 작은 둥근 물체(티끌·잡초 씨앗 등. 첫 임계값 아래)


@functools.lru_cache(maxsize=None)
def eyed_beans_gray_discs(n=30, n_discs=40, r=8, color=GRAY_DISC, seed=731):
    """eyed_beans(회색 종이 + 흰 여백, 콩 n 알) + 종이 색에 가까운 작은 둥근 물체(반지름 r px) n_discs 개('others').
    콩 몸통은 첫 임계값에서 점을 얻고, 눈은 다시 찾기 첫 번에서 점을 얻어 다시 찾기가 한 번 더 돕니다. 둥근 물체는 콩과
    크기를 견줄 만하지 않아 점을 얻지 못하고, 다시 찾기에서만 물체가 되어 두 번 모두 무리로 찾아집니다."""
    s = Scene("eyed_beans_gray_discs_%d_%d_%d" % (n, n_discs, r), MARGIN, 1.0, seed)
    box = s.box(PAPER)
    s.rect(box, GRAY_PAPER)
    _patterned(s, n, box, CREAM, EYE, 0.7, "side", 30, 22)
    y0, y1, x0, x1 = box
    placed = 0
    for _ in range(20000):
        if placed >= n_discs:
            break
        cy, cx = int(s.rng.uniform(y0 + r + 8, y1 - r - 8)), int(s.rng.uniform(x0 + r + 8, x1 - r - 8))
        if s.occ[cy - r - 4:cy + r + 5, cx - r - 4:cx + r + 5].any():
            continue
        s.disc(cy, cx, r, color)
        placed += 1
    assert placed == n_discs, (s.name, placed, n_discs)
    return s.finish(n_backgrounds=2)
