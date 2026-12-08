"""표본색만으로 하는 흐린 테두리 판정의 캐시(독립 검증 V-10. plantimg/pipeline.py 의 _cached).

약속
- _midtone_spans 와 _backdrop_check 의 결과는 (표본색, 범주 이름 순서, 배경 범주 이름)에만 달렸으므로, 같은 내용이면
  다시 계산하지 않고 기억한 값을 씁니다. 적중이든 아니든 돌려주는 값은 다시 계산한 값(_midtone_spans_compute,
  _backdrop_check_compute)과 같습니다.
- 키는 내용입니다: 표본을 튜플·목록·uint8 배열 어느 꼴로 줘도 값이 같으면 같은 키이고, 값이 하나라도 다르거나
  이름 순서·배경 이름이 다르면 다른 키입니다.
- 돌려주는 값은 늘 새 복사본입니다. 받은 목록·dict 를 고쳐도 다음 결과가 바뀌지 않습니다.
- 크기는 _MIDTONE_CACHE_MAX 개까지이고, 가장 오래 쓰지 않은 것부터 지웁니다.
- 여러 스레드가 함께 불러도 결과가 같습니다.
- analyze_image 의 값과 경고는 캐시와 상관없이 같습니다.
기대값의 출처: 캐시를 거치지 않는 계산 함수의 결과와 견줍니다(그 함수의 값 자체는 test_pipeline_warnings.py,
test_pipeline_backdrop_advice.py 가 독립 계산과 견줍니다). 이 파일의 시험은 캐시가 없는 f339e01 판에서 실패합니다.
"""

import copy
import threading
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pytest

from plantimg import pipeline
from plantimg.pipeline import _backdrop_check, _midtone_spans, analyze_image
from tests.acceptance import synth

S600 = 25.4 / 600
BLACK = synth.BLACK_BG_COLORS


@pytest.fixture(autouse=True)
def empty_cache():
    pipeline._midtone_cache_clear()
    yield
    pipeline._midtone_cache_clear()


def rect_scene(colors, shift=0):
    rgb = np.empty((60, 100, 3), dtype=np.uint8)
    rgb[...] = colors["배경"]
    rgb[10 + shift:30 + shift, 10:30] = colors["배"]
    rgb[11 + shift:29 + shift, 11:29] = colors["배유"]
    rgb[10:40, 50:80] = colors["배유"]
    return rgb


def many_samples(n_bg=30, n_each=30, n_categories=5, seed=3):
    """배경 표본 n_bg 개와 배경이 아닌 범주(n_categories - 1 개)마다 표본 n_each 개."""
    rng = np.random.default_rng(seed)
    base = {"배경": BLACK["배경"], "배유": BLACK["배유"], "배": BLACK["배"], "흰점": (250, 250, 250),
            "겨": (120, 90, 50), "녹색": (60, 140, 50)}
    names = list(base)[:n_categories]
    out = {}
    for k, name in enumerate(names):
        n = n_bg if k == 0 else n_each
        out[name] = np.clip(np.array(base[name]) + rng.integers(-8, 9, size=(n, 3)), 0, 255).tolist()
    return out


SAMPLE_SETS = [
    dict(BLACK),
    dict(synth.C01_COLORS),
    {"배경": (40, 80, 200), "배유": (205, 180, 120), "배": (122, 130, 160)},
    {"배경": BLACK["배경"], "배유": BLACK["배유"], "배": BLACK["배"], "흰점": (250, 250, 250)},
]


@pytest.mark.parametrize("samples", SAMPLE_SETS, ids=["검정", "C01", "파랑", "흰점"])
def test_적중과_미적중의_결과는_다시_계산한_값과_같다(samples):
    names = list(samples)
    want_spans = pipeline._midtone_spans_compute(samples, names, ["배경"])
    want_check = pipeline._backdrop_check_compute(samples, names, ["배경"])
    first = _midtone_spans(samples, names, ["배경"])
    second = _midtone_spans(samples, names, ["배경"])
    assert first == second == want_spans
    assert _backdrop_check(samples, names, ["배경"]) == _backdrop_check(samples, names, ["배경"]) == want_check
    info = pipeline._midtone_cache_info()
    assert (info["misses"], info["hits"], info["size"]) == (2, 2, 2)


def test_돌려준_값을_고쳐도_기억한_값은_바뀌지_않는다():
    samples = dict(BLACK)
    names = list(samples)
    want_spans = pipeline._midtone_spans_compute(samples, names, ["배경"])
    want_check = pipeline._backdrop_check_compute(samples, names, ["배경"])
    for _ in range(2):                                     # 미적중 때 받은 값, 적중 때 받은 값 모두 고쳐 봅니다
        spans = _midtone_spans(samples, names, ["배경"])
        assert spans == want_spans
        spans[0]["t_min"] = -1.0
        spans.append({"to": "가짜"})
        check = _backdrop_check(samples, names, ["배경"])
        assert check == want_check
        check["candidates"][0]["warning_categories"].append("가짜")
        check["example"] = "가짜"
    assert _midtone_spans(samples, names, ["배경"]) == want_spans
    assert _backdrop_check(samples, names, ["배경"]) == want_check
    # 받은 두 값은 서로 다른 객체입니다.
    a, b = _midtone_spans(samples, names, ["배경"]), _midtone_spans(samples, names, ["배경"])
    assert a == b and a is not b and all(x is not y for x, y in zip(a, b))


def test_키는_내용이라_꼴이_달라도_값이_같으면_적중하고_값이_다르면_다시_계산한다():
    names = list(BLACK)
    as_tuple = {k: tuple(v) for k, v in BLACK.items()}
    as_list = {k: list(v) for k, v in BLACK.items()}
    as_array = {k: np.array(v, dtype=np.uint8) for k, v in BLACK.items()}
    as_nested = {k: [list(v)] for k, v in BLACK.items()}            # 표본 하나를 목록으로 감싼 꼴
    results = [_midtone_spans(s, names, ["배경"]) for s in (as_tuple, as_list, as_array)]
    assert results[0] == results[1] == results[2]
    info = pipeline._midtone_cache_info()
    assert (info["misses"], info["hits"]) == (1, 2)
    # 모양이 (1, 3) 인 꼴은 다른 키로 보지만 결과는 같습니다.
    assert _midtone_spans(as_nested, names, ["배경"]) == results[0]
    # 값이 하나라도 다르면 다른 키입니다(1 단계 차이).
    changed = dict(as_tuple, 배=(171, 130, 70))
    got = _midtone_spans(changed, names, ["배경"])
    assert got == pipeline._midtone_spans_compute(changed, names, ["배경"])
    # 배경 이름·범주 순서가 다르면 다른 키입니다.
    other_bg = _midtone_spans(as_tuple, names, ["배유"])
    assert other_bg == pipeline._midtone_spans_compute(as_tuple, names, ["배유"])
    reordered = {k: as_tuple[k] for k in ("배", "배유", "배경")}
    assert _midtone_spans(reordered, list(reordered), ["배경"]) == pipeline._midtone_spans_compute(
        reordered, list(reordered), ["배경"])
    assert pipeline._midtone_cache_info()["misses"] == 5


def test_이름의_형이_다르면_다른_키다():
    a = {"배경": BLACK["배경"], 1: BLACK["배유"], 2: BLACK["배"]}
    b = {"배경": BLACK["배경"], True: BLACK["배유"], 2: BLACK["배"]}      # True == 1 이지만 다른 이름
    ka = pipeline._midtone_cache_key("spans", a, list(a), ["배경"])
    kb = pipeline._midtone_cache_key("spans", b, list(b), ["배경"])
    assert ka is not None and kb is not None and ka != kb
    assert _midtone_spans(b, list(b), ["배경"])[0]["from"] is True


def test_키를_만들_수_없으면_기억하지_않고_계산만_한다():
    bad = {"배경": "검정", "배유": BLACK["배유"]}                      # 숫자로 읽을 수 없는 표본
    assert pipeline._midtone_cache_key("spans", bad, list(bad), ["배경"]) is None
    with pytest.raises(ValueError):
        _midtone_spans(bad, list(bad), ["배경"])
    info = pipeline._midtone_cache_info()
    assert (info["uncached"], info["size"]) == (1, 0)


def test_크기는_상한까지이고_가장_오래_쓰지_않은_것부터_지운다(monkeypatch):
    monkeypatch.setattr(pipeline, "_MIDTONE_CACHE_MAX", 4)
    keep = dict(BLACK)
    _midtone_spans(keep, list(keep), ["배경"])
    for k in range(6):
        s = dict(BLACK, 배=(170, 130, 60 + k))
        _midtone_spans(s, list(s), ["배경"])
        _midtone_spans(keep, list(keep), ["배경"])                   # 자주 쓰는 것은 남습니다
    info = pipeline._midtone_cache_info()
    assert info["size"] == 4 and info["max"] == 4
    hits = info["hits"]
    _midtone_spans(keep, list(keep), ["배경"])
    assert pipeline._midtone_cache_info()["hits"] == hits + 1
    first = dict(BLACK, 배=(170, 130, 60))                             # 가장 오래된 것은 지워졌습니다
    _midtone_spans(first, list(first), ["배경"])
    assert pipeline._midtone_cache_info()["hits"] == hits + 1


def test_여러_스레드가_함께_불러도_결과가_같다():
    sets = [dict(BLACK, 배=(170, 130, 70 + k % 3)) for k in range(24)]
    want = {k: pipeline._midtone_spans_compute(s, list(s), ["배경"]) for k, s in enumerate(sets[:3])}
    want_check = {k: pipeline._backdrop_check_compute(s, list(s), ["배경"]) for k, s in enumerate(sets[:3])}
    barrier = threading.Barrier(8)

    def work(k):
        if k < 8:
            barrier.wait()
        s = sets[k]
        return k % 3, _midtone_spans(s, list(s), ["배경"]), _backdrop_check(s, list(s), ["배경"])

    with ThreadPoolExecutor(max_workers=8) as pool:
        got = list(pool.map(work, range(len(sets))))
    for j, spans, check in got:
        assert spans == want[j] and check == want_check[j]
    info = pipeline._midtone_cache_info()
    assert info["hits"] + info["misses"] == 2 * len(sets) and info["size"] == 6


def test_같은_표본으로_사진을_여러_장_처리하면_두_번째부터는_다시_계산하지_않고_값과_경고는_같다(monkeypatch):
    calls = []
    real = pipeline._midtone_spans_compute

    def counting(*args, **kwargs):
        calls.append(1)
        return real(*args, **kwargs)

    monkeypatch.setattr(pipeline, "_midtone_spans_compute", counting)
    colors = dict(BLACK)
    first = analyze_image(rect_scene(colors), colors, mm_per_px=S600, recipe="잎")
    n_first = len(calls)
    assert n_first == 1 + len(pipeline.BACKDROP_EXAMPLES)          # 판정 하나 + 후보 배경색마다 하나
    second = analyze_image(rect_scene(colors, shift=5), colors, mm_per_px=S600, recipe="잎")
    assert len(calls) == n_first                                     # 두 번째 사진에서는 다시 계산하지 않음
    pipeline._midtone_cache_clear()
    fresh = analyze_image(rect_scene(colors, shift=5), colors, mm_per_px=S600, recipe="잎")
    assert len(calls) == 2 * n_first
    for key in ("rows", "ratios", "colors", "excluded", "counts", "objects", "warnings"):
        assert second[key] == fresh[key], key
    assert np.array_equal(second["labels"], fresh["labels"])
    # 앞 사진의 경고를 고쳐도 뒤 사진의 경고는 그대로입니다(복사본).
    first["warnings"][0]["details"]["pairs"][0]["t_min"] = -1.0
    first["warnings"][0]["details"]["backdrop_check"]["candidates"].clear()
    third = analyze_image(rect_scene(colors, shift=5), colors, mm_per_px=S600, recipe="잎")
    assert third["warnings"] == fresh["warnings"]


def test_표본_30_30_범주_5_에서도_적중_결과는_같다():
    samples = many_samples()
    names = list(samples)
    first = _midtone_spans(samples, names, ["배경"])
    second = _midtone_spans(copy.deepcopy(samples), names, ["배경"])
    assert first == second and len(first) > 0
    assert pipeline._midtone_cache_info()["hits"] == 1
