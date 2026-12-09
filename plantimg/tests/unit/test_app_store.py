"""plantimg/app/store.py: 라벨 압축 보관(PHASE4_PLAN 3장 '메모리'). 되살리면 원래 라벨과 같아야 합니다."""

import importlib.util
import os
import zlib

import numpy as np
import pytest

from plantimg.api import analyze_image
from plantimg.app import store as S

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def load_tool():
    spec = importlib.util.spec_from_file_location("phase3_qa_tool_for_store",
                                                  os.path.join(ROOT, "tools", "phase3_qa.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def seed_labels():
    rgb, _ = load_tool().make_seed_scan()
    return analyze_image(rgb, auto=True, mm_per_px=25.4 / 600, settings={"split": True})["labels"]


def test_seed_scene_roundtrip_uint16(seed_labels):
    assert seed_labels.dtype == np.int32 and int(seed_labels.max()) == 40
    keep = seed_labels.copy()
    packed = S.pack_labels(seed_labels)
    assert np.array_equal(seed_labels, keep)                       # 넘긴 배열은 그대로
    assert packed.dtype == "<u2" and packed.shape == (1100, 1600) and packed.max_label == 40
    assert packed.nbytes == len(packed.data) < seed_labels.nbytes // 20
    back = S.unpack_labels(packed)
    assert back.dtype == np.int32 and np.array_equal(back, seed_labels)
    assert np.array_equal(np.frombuffer(zlib.decompress(packed.data), "<u2").reshape(1100, 1600), seed_labels)


def test_numbers_above_65535_are_kept_as_int32():
    labels = np.zeros((40, 50), np.int32)
    labels[3:9, 4:10] = 65535
    labels[20:30, 5:40] = 65536
    labels[35, 49] = 2 ** 31 - 1
    packed = S.pack_labels(labels)
    assert packed.dtype == "<i4" and packed.max_label == 2 ** 31 - 1
    assert np.array_equal(S.unpack_labels(packed), labels)
    small = labels.copy()
    small[small > 65535] = 7
    assert S.pack_labels(small).dtype == "<u2"
    assert np.array_equal(S.unpack_labels(S.pack_labels(small)), small)


def test_chunks_cross_row_blocks(monkeypatch):
    monkeypatch.setattr(S, "_CHUNK_PIXELS", 1000)                   # 줄 묶음 여러 개를 지나게 작게
    rng = np.random.default_rng(3)
    labels = rng.integers(0, 70000, size=(257, 333)).astype(np.int64)
    for level in (0, 1, 9):
        packed = S.pack_labels(labels, level)
        back = S.unpack_labels(packed)
        assert back.dtype == np.int32 and np.array_equal(back, labels)
    wide = rng.integers(0, 300, size=(3, 2500)).astype(np.uint16)  # 한 줄이 묶음보다 넓음
    assert np.array_equal(S.unpack_labels(S.pack_labels(wide)), wide)


def test_other_inputs():
    b = np.zeros((5, 7), bool)
    b[1:3, 2:5] = True
    assert np.array_equal(S.unpack_labels(S.pack_labels(b)), b.astype(np.int32))
    empty = np.zeros((0, 6), np.int32)
    back = S.unpack_labels(S.pack_labels(empty))
    assert back.shape == (0, 6) and back.dtype == np.int32
    zeros = np.zeros((300, 400), np.int32)
    p = S.pack_labels(zeros)
    assert p.max_label == 0 and np.array_equal(S.unpack_labels(p), zeros)


def test_bad_inputs():
    with pytest.raises(ValueError):
        S.pack_labels(-np.ones((2, 2), np.int32))
    with pytest.raises(ValueError):
        S.pack_labels(np.zeros((2, 2), np.float32))
    with pytest.raises(ValueError):
        S.pack_labels(np.zeros((2, 2, 2), np.int32))
    with pytest.raises(ValueError):
        S.pack_labels(np.full((2, 2), 2 ** 31, np.int64))
    with pytest.raises(ValueError):
        S.pack_labels(np.zeros((2, 2), np.int32), level=10)
    with pytest.raises(ValueError):
        S.unpack_labels(b"not packed")


def test_broken_data_is_reported():
    labels = np.arange(600, dtype=np.int32).reshape(20, 30)
    p = S.pack_labels(labels)
    for data in (p.data[:-5], p.data[:10], b"\x00" * 20, p.data + zlib.compress(b"xx")):
        bad = S.PackedLabels(shape=p.shape, dtype=p.dtype, max_label=p.max_label, data=data)
        with pytest.raises(ValueError):
            S.unpack_labels(bad)
    longer = S.PackedLabels(shape=(19, 30), dtype=p.dtype, max_label=p.max_label, data=p.data)
    with pytest.raises(ValueError):
        S.unpack_labels(longer)
    shorter = S.PackedLabels(shape=(21, 30), dtype=p.dtype, max_label=p.max_label, data=p.data)
    with pytest.raises(ValueError):
        S.unpack_labels(shorter)
    with pytest.raises(ValueError):
        S.unpack_labels(S.PackedLabels(shape=p.shape, dtype="<f4", max_label=0, data=p.data))
