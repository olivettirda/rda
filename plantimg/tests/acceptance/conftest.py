"""임시 수용 테스트의 공통 준비물입니다.

- 공개 함수는 plantimg.api 의 다섯 개만 부릅니다(docs/SPEC.md 8장).
- plantimg 를 테스트 시점에 불러옵니다. 다른 모듈이 아직 뼈대여서 가져오기가 실패해도
  테스트 수집은 되도록 하기 위해서입니다.
"""

from __future__ import annotations

import importlib

import pytest


@pytest.fixture
def api():
    """plantimg.api 모듈을 돌려드립니다."""
    return importlib.import_module("plantimg.api")


@pytest.fixture
def korean_dir(tmp_path):
    """한글·공백·괄호가 들어간 임시 폴더를 만들어 돌려드립니다."""
    d = tmp_path / "식물 영상 (시험 1)" / "벼 낟알_가나다"
    d.mkdir(parents=True)
    return d
