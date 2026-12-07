"""화면과 테스트가 부르는 공개 함수 다섯 개(docs/SPEC.md 8장).

내부 구조는 자유이지만, 바깥에서는 이 파일의 함수만 부릅니다.
"""

from .io import read_image, write_image
from .measure import measure_objects
from .segment import classify_by_samples
from .split import split_touching

__all__ = [
    "read_image",
    "write_image",
    "measure_objects",
    "split_touching",
    "classify_by_samples",
]
