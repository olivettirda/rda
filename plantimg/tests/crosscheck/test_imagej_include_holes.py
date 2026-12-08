"""실제 ImageJ 1.54p 의 Analyze Particles 결과와 plantimg.pipeline.separate_objects 를 견줍니다.

자료: tests/crosscheck/data/imagej_include_holes/imagej_include_holes.npz (만든 방법은 같은 폴더의 README.md).
무작위 이진 영상 70장(160 × 220)마다 16가지 조건(Include holes 켬/끔 × Exclude on edges 켬/끔 ×
최소 크기 0/12.5/50/200 px)으로 ImageJ 를 돌려, 남은 입자의 (XStart, YStart, Area) 를 적어 둔 것입니다.
이 시험을 돌리는 데 java 와 ImageJ 는 필요 없습니다.

견주는 값: 물체마다 (첫 픽셀 x, 첫 픽셀 y, 넓이 px) 의 목록(래스터 순서).
- Include holes 끔(fill=False): 모든 실행에서 목록이 똑같아야 합니다.
- Include holes 켬 + Exclude on edges 끔: 똑같아야 합니다.
- Include holes 켬 + Exclude on edges 켬: ImageJ 목록은 우리 목록에 순서대로 모두 있어야 하고, 우리에게만 있는
  물체는 모두 '테두리에 닿아 빠진 물체의 자기 구멍 안에 있던 물체(풀어 준 물체)'여야 합니다. 이것은 V-D4-01 의
  '일부러 다르게 한 곳' 하나입니다(plantimg/pipeline.py 첫머리). 풀어 준 물체가 든 곳은 이 시험 안에서
  scipy.ndimage.binary_fill_holes 로 따로 계산합니다(구현의 코드를 쓰지 않음).
"""

import os

import numpy as np
from scipy import ndimage

from plantimg.pipeline import separate_objects

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "imagej_include_holes",
                    "imagej_include_holes.npz")
S8 = np.ones((3, 3), dtype=bool)


def load():
    d = np.load(DATA)
    n, height, width = (int(v) for v in d["shape"])
    masks = np.unpackbits(d["masks_packed"], axis=-1)[..., :width].astype(bool)
    assert masks.shape == (n, height, width)
    part_run = d["part_run"]
    starts = np.searchsorted(part_run, np.arange(len(d["run_mask"]) + 1))
    assert np.all(np.diff(part_run) >= 0)
    runs = []
    for k in range(len(d["run_mask"])):
        a, b = starts[k], starts[k + 1]
        ref = list(zip(d["part_xstart"][a:b].tolist(), d["part_ystart"][a:b].tolist(), d["part_area"][a:b].tolist()))
        runs.append({
            "mask": int(d["run_mask"][k]),
            "fill": bool(d["run_include_holes"][k]),
            "exclude_edges": bool(d["run_exclude_edges"][k]),
            "min_px": float(d["run_min_px"][k]),
            "imagej": ref,
        })
    return str(d["imagej_version"]), [str(s) for s in d["mask_names"]], masks, runs


def our_list(labels, n_objects):
    """물체마다 (첫 픽셀 x, 첫 픽셀 y, 넓이 px). 첫 픽셀은 래스터 순서로 처음 만나는 픽셀입니다."""
    out = []
    slices = ndimage.find_objects(labels, max_label=n_objects)
    area = np.bincount(labels.ravel(), minlength=n_objects + 1)
    for k in range(1, n_objects + 1):
        sy, sx = slices[k - 1]
        row = labels[sy.start, sx.start:sx.stop]
        out.append((int(sx.start + np.argmax(row == k)), int(sy.start), int(area[k])))
    return out


def released_region(mask):
    """영상 테두리에 닿은 8-연결 조각마다 그 조각 하나를 벽으로 본 자기 구멍(binary_fill_holes)을 합친 곳."""
    comp, n = ndimage.label(mask, structure=S8)
    region = np.zeros(mask.shape, dtype=bool)
    for k, sl in enumerate(ndimage.find_objects(comp), start=1):
        sy, sx = sl
        if not (sy.start == 0 or sx.start == 0 or sy.stop == mask.shape[0] or sx.stop == mask.shape[1]):
            continue
        own = comp == k
        region |= ndimage.binary_fill_holes(own) & ~own
    return region


def settings_of(run):
    min_px = run["min_px"]
    return {"split": False, "fill": run["fill"], "exclude_edges": run["exclude_edges"],
            "min_area_px": int(min_px) if min_px == int(min_px) else min_px}


def test_ImageJ_1_54p_Analyze_Particles_와_같다():
    version, names, masks, runs = load()
    assert version == "1.54p"
    assert masks.shape == (70, 160, 220) and len(runs) == 1120
    exact = {(False, False): 0, (False, True): 0, (True, False): 0, (True, True): 0}
    released_runs = 0
    released_objects = 0
    region_cache = {}
    for k, run in enumerate(runs):
        mask = masks[run["mask"]]
        res = separate_objects(mask, "종자", settings=settings_of(run), mm_per_px=None)
        ours = our_list(res["labels"], res["n_objects"])
        ref = run["imagej"]
        where = (k, names[run["mask"]], settings_of(run))
        if not (run["fill"] and run["exclude_edges"]):
            assert ours == ref, where
            exact[(run["fill"], run["exclude_edges"])] += 1
            continue
        # Include holes 켬 + Exclude on edges 켬: ImageJ 목록은 우리 목록의 부분열(순서 그대로)
        ref_set = set(ref)
        assert len(ref_set) == len(ref)
        assert [t for t in ours if t in ref_set] == ref, where
        extra = [t for t in ours if t not in ref_set]
        if not extra:
            exact[(True, True)] += 1
            continue
        if run["mask"] not in region_cache:
            region_cache[run["mask"]] = released_region(mask)
        region = region_cache[run["mask"]]
        index = {t: i + 1 for i, t in enumerate(ours)}
        for t in extra:
            assert ((res["labels"] == index[t]) <= region).all(), ("풀어 준 물체가 아닌데 우리에게만 있습니다", where, t)
        released_runs += 1
        released_objects += len(extra)
        assert res["counts"]["released_from_edge"] >= 1, where
    print("\nImageJ %s 대조: 실행 %d회(영상 %d장, 고른 것 없이 모두)" % (version, len(runs), len(masks)))
    print("  목록이 똑같음: Include holes 끔·가장자리 끔 %d, 끔·켬 %d, 켬·끔 %d, 켬·켬 %d"
          % (exact[(False, False)], exact[(False, True)], exact[(True, False)], exact[(True, True)]))
    print("  켬·켬에서 우리에게만 풀어 준 물체가 있는 실행 %d회(물체 %d개). 모두 테두리 물체의 자기 구멍 안입니다."
          % (released_runs, released_objects))
    assert sum(exact.values()) + released_runs == len(runs)
    assert exact[(False, False)] == exact[(False, True)] == exact[(True, False)] == 280


def strip_edge(mask):
    """영상 테두리에 닿은 8-연결 조각을 지운 영상(이 시험 안에서 따로 계산합니다)."""
    comp, _ = ndimage.label(mask, structure=S8)
    edge = np.unique(np.concatenate([comp[0], comp[-1], comp[:, 0], comp[:, -1]]))
    return mask & ~np.isin(comp, edge[edge > 0])


def test_켬켬_목록은_테두리_조각을_지운_영상의_ImageJ_결과와_넓이까지_같다():
    """검증 지적 VH-N2(2026-12-08): 위 시험은 켬·켬에서 풀어 준 물체의 '자리'만 봅니다.

    여기서는 영상 테두리에 닿은 8-연결 조각을 지운 영상(strip_masks)을 실제 ImageJ 1.54p 로 돌린 결과
    (Include holes 켬 + Exclude on edges 켬 × 최소 크기 4가지, 280회)와, 원래 영상을 켬·켬으로 돌린 우리 목록을
    (첫 픽셀 x, 첫 픽셀 y, 넓이 px) 까지 견줍니다. 풀어 준 물체는 ImageJ 에서 '테두리 물체가 없었다면 남았을 물체'와
    같아야 합니다.
    """
    d = np.load(DATA)
    n, height, width = (int(v) for v in d["shape"])
    masks = np.unpackbits(d["masks_packed"], axis=-1)[..., :width].astype(bool)
    strip_masks = np.unpackbits(d["strip_masks_packed"], axis=-1)[..., :width].astype(bool)
    assert strip_masks.shape == masks.shape == (n, height, width)
    for i in range(n):
        assert (strip_masks[i] == strip_edge(masks[i])).all(), i
    part_run = d["strip_part_run"]
    assert np.all(np.diff(part_run) >= 0)
    n_runs = len(d["strip_run_mask"])
    assert n_runs == 280
    starts = np.searchsorted(part_run, np.arange(n_runs + 1))
    same = 0
    released_runs = 0
    for k in range(n_runs):
        a, b = starts[k], starts[k + 1]
        ref = list(zip(d["strip_part_xstart"][a:b].tolist(), d["strip_part_ystart"][a:b].tolist(),
                       d["strip_part_area"][a:b].tolist()))
        run = {"fill": True, "exclude_edges": True, "min_px": float(d["strip_run_min_px"][k])}
        mask = masks[int(d["strip_run_mask"][k])]
        res = separate_objects(mask, "종자", settings=settings_of(run), mm_per_px=None)
        assert our_list(res["labels"], res["n_objects"]) == ref, (k, settings_of(run))
        same += 1
        released_runs += res["counts"]["released_from_edge"] > 0
    print("\n테두리 조각을 지운 영상의 ImageJ 결과와 켬·켬 목록이 똑같음: %d/%d회(풀어 준 물체가 있는 실행 %d회)"
          % (same, n_runs, released_runs))
    assert released_runs >= 1
