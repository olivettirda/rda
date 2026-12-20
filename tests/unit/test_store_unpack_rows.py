"""plantimg.app.store.unpack_rows(Phase 6 설계 2.10): 줄 범위만 푼 값이 unpack_labels(p)[r0:r1] 와 같습니다."""

import os
import sys

import numpy as np
import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from plantimg.app.store import pack_labels, unpack_labels, unpack_rows  # noqa: E402


@pytest.mark.parametrize("hi,dtype", [(300, "<u2"), (70000, "<i4")])
def test_random_ranges_match_full_unpack(hi, dtype):
    rng = np.random.default_rng(hi)
    lab = rng.integers(0, hi, size=(1500, 997)).astype(np.int32)
    lab[lab % 7 == 0] = 0
    p = pack_labels(lab)
    assert p.dtype == dtype
    full = unpack_labels(p)
    for r0, r1 in [(0, 0), (0, 1), (0, 1500), (1499, 1500), (1500, 1500), (3, 4)] + [
            tuple(sorted(int(v) for v in rng.integers(0, 1501, 2))) for _ in range(40)]:
        got = unpack_rows(p, r0, r1)
        assert got.dtype == np.int32 and got.shape == (r1 - r0, 997)
        assert np.array_equal(got, full[r0:r1]), (r0, r1)


def test_large_chunked_image():
    # 줄 묶음(약 400만 픽셀)을 넘는 영상에서 묶음 경계를 지나는 범위
    lab = np.zeros((5000, 2100), dtype=np.int32)
    lab[100:4900:7, 50:2000:3] = np.arange(1, 1 + len(range(100, 4900, 7)))[:, None]
    p = pack_labels(lab)
    for r0, r1 in [(1990, 2010), (0, 5000), (4000, 4001), (1, 4999)]:
        assert np.array_equal(unpack_rows(p, r0, r1), lab[r0:r1])


@pytest.mark.parametrize("r0,r1", [(-1, 3), (3, 2), (0, 11), (True, 3), (0.5, 3), ("1", 3)])
def test_bad_range(r0, r1):
    p = pack_labels(np.zeros((10, 4), dtype=np.int32))
    with pytest.raises(ValueError):
        unpack_rows(p, r0, r1)


def test_not_packed():
    with pytest.raises(ValueError):
        unpack_rows(np.zeros((3, 3)), 0, 1)
