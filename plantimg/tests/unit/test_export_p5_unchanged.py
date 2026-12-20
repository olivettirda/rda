"""Phase 5: 색 열을 켜지 않은 내보내기는 바탕 1bf70fc 와 같습니다(DESIGN_P5 6.2 ⑥, 4.1).

바탕 지문 tests/unit/data/export_p5_base.json 은 `git archive 1bf70fc` 를 따로 푼 트리에서
tests/unit/export_p5_scenes.py 로 한 번 만들었습니다(새 열·줄·키를 빼지 않은 지문, 분석조건.json 의 recipe.file 포함).
"""

import copy
import json
import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import export_p5_scenes as P  # noqa: E402
import export_sg_scenes as E  # noqa: E402

from plantimg.export import export_results  # noqa: E402

with open(os.path.join(HERE, "data", "export_p5_base.json"), encoding="utf-8") as _f:
    BASE = json.load(_f)


@pytest.fixture(scope="module")
def now_prints(tmp_path_factory):
    work = str(tmp_path_factory.mktemp("p5_unchanged"))
    cases = P.case_fingerprints(ROOT, work)
    cases["세션|seed_shape|분리 켬|mm|3 뺌"] = P.session_fingerprint(ROOT, work)
    return cases


def test_바탕_지문의_사례가_모두_있다():
    names = [c[0] for c in E.CASES] + ["세션|seed_shape|분리 켬|mm|3 뺌"]
    assert sorted(BASE["cases"]) == sorted(names)
    assert BASE["base"] == "1bf70fc"
    assert "흐린 정조|표본색|종자|mm|Feret" in BASE["cases"]


@pytest.mark.parametrize("name", sorted(BASE["cases"]))
def test_색_열을_켜지_않은_내보내기는_바탕과_같다(now_prints, name):
    base, now = BASE["cases"][name], now_prints[name]
    for key in base:
        assert now[key] == base[key], (name, key)
    # 레시피 기록은 file(레시피 dict 전체)까지 같아야 합니다(고침 C-08)
    if name.startswith("세션"):
        assert now["json_recipe"]["file"]["id"] == "seed_shape"
        assert "group" not in now["json_recipe"]["file"] and "kind" not in now["json_recipe"]["file"]


def _blurry_case(tmp, flags=None, strip=False):
    case = next(c for c in E.CASES if c[0].startswith("흐린 정조"))
    rgbs = E.scenes(ROOT)
    name, parts, kw = case
    (scene, args), = parts
    res = E.analyze(rgbs[scene], args)
    if strip:
        res = dict(res)
        res["ratios"] = None
        res["colors"] = None
    path = E.write_scene(os.path.join(tmp, "원본 사진"), scene, rgbs[scene])
    item = E.entry(path, res, args["excluded"], args["scale"])
    item.update(flags or {})
    out = export_results([item], os.path.join(tmp, "결과"), now=E.NOW, **kw)
    return res, out


def test_표지_없는_표본색_결과는_ratios_colors_를_지운_결과와_같다(tmp_path):
    """⑥-ㄴ(고침 C-01): 결과 값으로 열을 짐작하면(1판 규칙) 이 시험이 실패합니다."""
    res, plain = _blurry_case(str(tmp_path / "가"))
    assert res["ratios"] is not None and res["colors"] is not None
    assert res["category_names"] == ["배경", "낟알", "어두운 부분"]
    _, stripped = _blurry_case(str(tmp_path / "나"), strip=True)
    a = P.full_fingerprint(plain["folder"])
    b = P.full_fingerprint(stripped["folder"])
    assert a == b
    # 표지를 켜면 같은 결과에서 열이 생깁니다(시험이 실제로 갈래를 가르는지 확인)
    _, flagged = _blurry_case(str(tmp_path / "다"), {"category_columns": True, "color_columns": True})
    c = P.full_fingerprint(flagged["folder"])
    assert c["csv_header"] != a["csv_header"]
    assert "낟알_px" in c["csv_header"] and "평균색_L*" in c["csv_header"]
    assert "낟알_px" not in a["csv_header"]
