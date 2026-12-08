"""화면과 테스트가 부르는 공개 함수(docs/SPEC.md 8장의 다섯 개와 analyze_image).

내부 구조는 자유이지만, 바깥에서는 이 파일의 함수만 부릅니다.

- SPEC 8장의 다섯 함수: read_image, write_image, measure_objects, split_touching, classify_by_samples.
  이름·인자·돌려주는 값은 명세 그대로입니다.
- 여섯 번째(사용자 결정 2026-12-08, SPEC 8장의 다섯 함수에 더함): analyze_image.
  사진 한 장을 SPEC 3장의 순서(분류 → 잡티·분리·구멍·가장자리·최소 면적 → 계측 → 색 범주 비율·평균 색)로
  끝까지 처리합니다. plantimg.pipeline.analyze_image 와 같은 함수(같은 객체)입니다. 화면(Phase 4)과
  일괄 처리(Phase 7)가 같은 순서를 쓰도록 공개합니다(docs/DECISIONS.md D5).
"""

from .io import read_image, write_image
from .measure import measure_objects
from .pipeline import analyze_image
from .segment import classify_by_samples
from .split import split_touching

__all__ = [
    "read_image",
    "write_image",
    "measure_objects",
    "split_touching",
    "classify_by_samples",
    "analyze_image",
]
