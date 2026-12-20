"""Phase 6: 부분 영역을 쓰지 않으면 내보내기가 바탕 23108ed 와 같습니다(DESIGN_P6 5.9).

바탕 지문 tests/unit/data/export_p6_base.json 은 `git archive 23108ed` 를 따로 푼 트리에서
tests/unit/export_p6_scenes.py 로 한 번 만들었습니다. 세션 사례는 지금 트리에서 Session(part_recipes=True,
regions_dir=…) 로 켭니다(바탕 트리에는 그 인자가 없어 {}).
"""

import json
import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import export_p6_scenes as P6  # noqa: E402
import export_sg_scenes as E  # noqa: E402

with open(os.path.join(HERE, "data", "export_p6_base.json"), encoding="utf-8") as _f:
    BASE = json.load(_f)


@pytest.fixture(scope="module")
def now_prints(tmp_path_factory):
    work = str(tmp_path_factory.mktemp("p6_unchanged"))
    cases = P6.case_fingerprints(ROOT, work)
    cases.update(P6.session_fingerprints(ROOT, work))
    return cases


def test_바탕_지문의_사례가_모두_있다():
    names = [c[0] for c in E.CASES] + list(P6.SESSION_CASES)
    assert sorted(BASE["cases"]) == sorted(names)
    assert BASE["base"] == "23108ed"


def test_세션은_부분_영역을_켠_채로_만든다(tmp_path):
    extra = P6._session_extra(str(tmp_path))
    assert extra == {"part_recipes": True, "regions_dir": os.path.join(str(tmp_path), "영역")}


@pytest.mark.parametrize("name", sorted(BASE["cases"]))
def test_부분_영역을_쓰지_않은_내보내기는_바탕과_같다(now_prints, name):
    base, now = BASE["cases"][name], now_prints[name]
    assert set(now) == set(base)
    for key in base:
        assert now[key] == base[key], (name, key)
    # 영역 폴더도, 분석조건.json 의 parts 키도 없습니다
    assert now["has_regions_dir"] is False
    assert "parts" not in now["json_keys"] and "summary_parts" not in now["json_keys"]
