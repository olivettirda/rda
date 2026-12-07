"""plantimg.api.measure_objects 를 두 번째 이식본과 크게 비교하는 스크립트입니다.

쓰는 법(프로젝트 루트에서)
    python tools/crosscheck_measure.py 3000
    python tools/crosscheck_measure.py 5000 --seed 7 --max-side 96
    python tools/crosscheck_measure.py 3000 --third /경로/refproj   # 세 번째 구현도 함께 비교

하는 일
- tests/crosscheck/test_measure_differential.py 의 생성기로 무작위 마스크를 N개 만듭니다
  (종류 11가지를 돌아가며, 크기는 작은 것·중간·큰 것을 섞습니다).
- 마스크마다 plantimg.api.measure_objects 와 tests/crosscheck/ij_port_reference.py 의
  analyze_particles 를 돌려 물체 수, 순서, ImageJ 키 20개를 비교합니다
  (상대오차 1e-9, 각도는 절대 1e-7 도).
- 다르면 재현 마스크를 가장 작게 줄여서 보여 줍니다.
- 끝에 종류별 건수, 물체 수, 키별 최대 오차를 적습니다. 설명되지 않은 다름이 있으면 종료 코드가 1 입니다.
- '축척을 준 경우의 Feret 동률'은 따로 셉니다. ImageJ 는 좌표 차에 pixelWidth 를 곱한 뒤 거리를
  비교하므로, 픽셀로는 거리가 똑같은 꼭짓점 쌍이 둘 이상일 때 반올림에 따라 다른 쌍을 고릅니다.
  plantimg 는 픽셀 단위에서 쌍을 정하므로 FeretX, FeretY, FeretAngle 만 달라집니다(Feret 값은 같습니다).
  이것까지 실패로 치려면 --strict 를 붙이십시오.

--third 로 준 폴더에는 plantimg/api.py 가 있어야 합니다(수용 테스트 작성자가 따로 쓴 확인용 구현).
그 구현은 정밀 이식본이 아니므로 허용오차를 느슨하게(--third-rel, 기본 1e-6) 따로 셉니다.
"""

import argparse
import importlib.util
import math
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import numpy as np  # noqa: E402

from plantimg import api  # noqa: E402
from tests.crosscheck.ij_port_reference import IJ_KEYS, analyze_particles  # noqa: E402
from tests.crosscheck.test_measure_differential import (  # noqa: E402
    ANGLE_KEYS,
    KINDS,
    MM_CHOICES,
    compare_rows,
    make_mask,
    mask_to_text,
)


def _measure_pair(mask, mm):
    got = api.measure_objects(mask, mm_per_px=mm)
    ref = analyze_particles(mask.tolist(), pixel_size=1.0 if mm is None else mm)
    return got, ref


def _fails(mask, mm):
    """이 마스크에서 두 구현이 다르면 참입니다(예외도 다름으로 칩니다)."""
    if mask.size == 0:
        return False
    try:
        got, ref = _measure_pair(mask, mm)
    except Exception:
        return True
    return bool(compare_rows(got, ref))


_FERET_END_KEYS = ("FeretX", "FeretY", "FeretAngle")


def is_scaled_feret_tie(mask, mm, diffs):
    """다름이 '축척을 준 경우의 Feret 동률'뿐인지 봅니다.

    조건: 축척을 줬고, 다른 키가 FeretX·FeretY·FeretAngle 뿐이고, 축척 없이 재면 두 구현이 같습니다.
    """
    if mm is None or not diffs:
        return False
    if any(d[1] not in _FERET_END_KEYS for d in diffs):
        return False
    try:
        got, ref = _measure_pair(mask, None)
    except Exception:
        return False
    return not compare_rows(got, ref)


def shrink(mask, mm):
    """다름이 남아 있는 한 줄·칸·픽셀을 지워 가장 작은 재현 마스크를 찾습니다."""
    m = mask.copy()
    changed = True
    while changed:
        changed = False
        # 줄과 칸을 지웁니다.
        for axis in (0, 1):
            i = 0
            while i < m.shape[axis] and m.shape[axis] > 1:
                cand = np.delete(m, i, axis=axis)
                if _fails(cand, mm):
                    m = cand
                    changed = True
                else:
                    i += 1
        # 픽셀을 하나씩 끕니다.
        ys, xs = np.nonzero(m)
        for y, x in zip(ys.tolist(), xs.tolist()):
            cand = m.copy()
            cand[y, x] = False
            if _fails(cand, mm):
                m = cand
                changed = True
    return m


def _load_third(path):
    """세 번째 구현(폴더 안의 plantimg/api.py)을 다른 이름으로 불러옵니다."""
    pkg_dir = os.path.join(path, "plantimg")
    init = os.path.join(pkg_dir, "__init__.py")
    spec = importlib.util.spec_from_file_location(
        "refproj_plantimg", init, submodule_search_locations=[pkg_dir]
    )
    pkg = importlib.util.module_from_spec(spec)
    sys.modules["refproj_plantimg"] = pkg
    spec.loader.exec_module(pkg)
    spec2 = importlib.util.spec_from_file_location("refproj_plantimg.api", os.path.join(pkg_dir, "api.py"))
    mod = importlib.util.module_from_spec(spec2)
    sys.modules["refproj_plantimg.api"] = mod
    spec2.loader.exec_module(mod)
    return mod


def _rel(a, b, key):
    a = float(a)
    b = float(b)
    if math.isnan(a) and math.isnan(b):
        return 0.0
    if math.isnan(a) or math.isnan(b) or math.isinf(a) or math.isinf(b):
        return 0.0 if a == b else float("inf")
    if key in ANGLE_KEYS:
        return abs(a - b)
    den = max(abs(a), abs(b))
    return 0.0 if den == 0 else abs(a - b) / den


def _pick_side(rng, i, max_side):
    """마스크마다 한 변의 최대 길이를 고릅니다(작은 것 60 %, 중간 30 %, 큰 것 10 %)."""
    u = i % 10
    if u < 6:
        return int(rng.integers(3, 25))
    if u < 9:
        return int(rng.integers(25, max(26, max_side // 2 + 1)))
    return int(rng.integers(max(26, max_side // 2), max_side + 1))


def main(argv=None):
    ap = argparse.ArgumentParser(description="measure_objects 와 두 번째 ImageJ 이식본의 차분 시험")
    ap.add_argument("count", type=int, nargs="?", default=3000, help="마스크 개수(기본 3000)")
    ap.add_argument("--seed", type=int, default=1, help="난수 시드(기본 1)")
    ap.add_argument("--max-side", type=int, default=96, help="마스크 한 변의 최대 길이(기본 96)")
    ap.add_argument("--third", default=None, help="세 번째 구현이 든 폴더(plantimg/api.py 가 있어야 합니다)")
    ap.add_argument("--third-rel", type=float, default=1e-6, help="세 번째 구현의 허용 상대오차(기본 1e-6)")
    ap.add_argument("--max-report", type=int, default=5, help="자세히 보여 줄 다름의 최대 건수")
    ap.add_argument("--strict", action="store_true", help="축척을 준 경우의 Feret 동률도 실패로 칩니다")
    args = ap.parse_args(argv)

    third = _load_third(args.third) if args.third else None
    rng = np.random.default_rng(args.seed)
    t0 = time.time()
    per_kind = dict((k, [0, 0, 0]) for k in KINDS)      # 마스크 수, 물체 수, 다른 마스크 수
    max_err = dict((k, 0.0) for k in IJ_KEYS)
    n_objects = 0
    n_with_mm = 0
    failures = []          # 설명되지 않은 다름
    feret_ties = []        # 축척을 준 경우의 Feret 동률(알려진 차이)
    third_stats = {"masks": 0, "count_diff": 0, "objects": 0, "errors": 0, "xy_in_px": 0}
    third_max = {}
    third_bad = {}
    for i in range(args.count):
        kind = KINDS[i % len(KINDS)]
        mask = make_mask(rng, kind, _pick_side(rng, i, args.max_side))
        mm = MM_CHOICES[int(rng.integers(0, len(MM_CHOICES)))]
        if mm is not None:
            n_with_mm += 1
        try:
            got, ref = _measure_pair(mask, mm)
            diffs = compare_rows(got, ref)
        except Exception as exc:        # 어느 한쪽이 예외를 내면 다름으로 적습니다.
            got, ref = [], []
            diffs = [(-1, "exception", repr(exc), None)]
        per_kind[kind][0] += 1
        per_kind[kind][1] += len(ref)
        n_objects += len(ref)
        if len(got) == len(ref):
            for g, r in zip(got, ref):
                for key in IJ_KEYS:
                    if key in g:
                        e = _rel(g[key], r[key], key)
                        if e > max_err[key]:
                            max_err[key] = e
        if diffs:
            per_kind[kind][2] += 1
            if is_scaled_feret_tie(mask, mm, diffs):
                feret_ties.append((i, kind, mm, diffs, mask))
            else:
                failures.append((i, kind, mm, diffs, mask))

        if third is not None:
            third_stats["masks"] += 1
            try:
                t_rows = third.measure_objects(mask, mm_per_px=mm)
            except Exception:
                third_stats["errors"] += 1
                t_rows = None
            if t_rows is not None:
                if len(t_rows) != len(ref):
                    third_stats["count_diff"] += 1
                else:
                    # 세 번째 구현도 훑는 순서대로 물체를 내므로 순서 그대로 비교합니다.
                    scale = 1.0 if mm is None else mm
                    for t, r in zip(t_rows, ref):
                        third_stats["objects"] += 1
                        for key in IJ_KEYS:
                            if key not in t:
                                continue
                            e = _rel(t[key], r[key], key)
                            if key in ("X", "Y") and mm is not None:
                                # 세 번째 구현은 축척을 줘도 X, Y 를 픽셀로 둡니다. 두 관례를 다 받아 주고 따로 셉니다.
                                e_px = _rel(float(t[key]) * scale, r[key], key)
                                if e_px < e:
                                    e = e_px
                                    third_stats["xy_in_px"] += 1
                            third_max[key] = max(third_max.get(key, 0.0), e)
                            tol = 1e-4 if key in ANGLE_KEYS else args.third_rel
                            if e > tol:
                                third_bad[key] = third_bad.get(key, 0) + 1

    dt = time.time() - t0
    to_show = failures + (feret_ties if args.strict or not failures else [])
    for n, (i, kind, mm, diffs, mask) in enumerate(to_show[: args.max_report]):
        print("=" * 70)
        tag = "Feret 동률(축척)" if is_scaled_feret_tie(mask, mm, diffs) else "설명되지 않은 다름"
        print("다름 #%d [%s]: 마스크 번호 %d, 종류 %s, mm_per_px=%r, 크기 %s" % (n + 1, tag, i, kind, mm, mask.shape))
        for d in diffs[:8]:
            print("   물체 %s, 키 %s: plantimg=%r, 이식본=%r" % d)
        small = shrink(mask, mm)
        print("   가장 작게 줄인 재현 마스크 %s:" % (small.shape,))
        print("   " + mask_to_text(small).replace("\n", "\n   "))
        try:
            g2, r2 = _measure_pair(small, mm)
            for d in compare_rows(g2, r2)[:8]:
                print("   (줄인 마스크) 물체 %s, 키 %s: plantimg=%r, 이식본=%r" % d)
        except Exception as exc:
            print("   (줄인 마스크) 예외: %r" % (exc,))

    print("=" * 70)
    print("마스크 %d개(시드 %d, 최대 변 %d), 물체 %d개, 축척을 준 마스크 %d개, %.1f초"
          % (args.count, args.seed, args.max_side, n_objects, n_with_mm, dt))
    print("종류별: 마스크 수 / 물체 수 / 다른 마스크 수")
    for k in KINDS:
        print("   %-10s %6d %8d %6d" % (k, per_kind[k][0], per_kind[k][1], per_kind[k][2]))
    print("키별 최대 오차(각도는 절대오차[도], 나머지는 상대오차):")
    print("   " + ", ".join("%s=%.3g" % (k, max_err[k]) for k in IJ_KEYS))
    print("plantimg 와 두 번째 이식본이 다른 마스크: %d개 = 축척을 준 경우의 Feret 동률 %d개 + 그 밖의 다름 %d개"
          % (len(failures) + len(feret_ties), len(feret_ties), len(failures)))
    if third is not None:
        print("-" * 70)
        print("세 번째 구현(%s): 마스크 %d개, 예외 %d개, 물체 수가 다른 마스크 %d개, 짝지어 비교한 물체 %d개"
              % (args.third, third_stats["masks"], third_stats["errors"], third_stats["count_diff"], third_stats["objects"]))
        print("   키별 최대 오차(두 번째 이식본 대비): "
              + ", ".join("%s=%.3g" % (k, third_max[k]) for k in IJ_KEYS if k in third_max))
        print("   허용오차(상대 %.0e, 각도 1e-4) 를 넘은 물체 수: " % args.third_rel
              + (", ".join("%s=%d" % (k, third_bad[k]) for k in IJ_KEYS if k in third_bad) or "없음"))
        print("   축척을 줬는데 X, Y 가 픽셀 단위로 나온 값: %d개(ImageJ 와 plantimg 는 mm 로 바꿉니다)" % third_stats["xy_in_px"])
        missing = [k for k in IJ_KEYS if k not in third_max]
        if missing:
            print("   세 번째 구현에 없는 키: " + ", ".join(missing))
    if failures or (args.strict and feret_ties):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
