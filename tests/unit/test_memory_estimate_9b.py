"""메모리 어림값이 가장 무거운 분석 조합을 덮는지 봅니다(Phase 9b 독립 재확인 R9b-RC-01).

'붙은 물체 분리'와 '까락·지경 제거'를 함께 켠 9900×14000 합성 사진 분석의 최대 메모리는
1816 MiB(ru_maxrss/1024), 곧 픽셀당 13.74 바이트로 재었습니다(재확인 보고의 bench_split_thin.py).
어림값이 이보다 작으면 남은 메모리가 그 사이인 PC 에서 '메모리가 모자랄 수 있습니다' 주의가 뜨지 않습니다.
"""
from plantimg.app import session

MEASURED_MAX_MIB = 1816                 # 분리 + 까락·지경 제거(원형 6), 9900×14000, 재확인 실측
PIXELS = 9900 * 14000


def test_어림값이_분리와_까락_제거를_함께_켠_최대_메모리를_덮는다():
    measured = MEASURED_MAX_MIB * 1024 * 1024
    assert session.MEMORY_BYTES_PER_PIXEL * PIXELS >= measured


def test_어림값은_정수_바이트다():
    assert isinstance(session.MEMORY_BYTES_PER_PIXEL, int) and session.MEMORY_BYTES_PER_PIXEL > 0
