"""붙은 물체 분리(plantimg.split)의 속도를 큰 영상에서 잽니다.

쓰는 법(프로젝트 루트에서):
    python tools/bench_split.py                 # 4960x7016, 낟알 300개(그중 30쌍은 맞닿음)
    python tools/bench_split.py --repeat 5
    python tools/bench_split.py --width 2480 --height 3508 --grains 80 --pairs 8
    python tools/bench_split.py --compare-port  # ImageJ 소스 이식본과 넓이 비교(느림, 1~2분)

단위 시험(pytest)에 넣기에는 오래 걸리는 확인을 여기서 합니다. 영상은 난수 씨앗으로 만든 합성
마스크이며, 실제 사진이 아닙니다. 낟알 크기는 600 dpi 로 찍은 벼 낟알(장축 약 6~7 mm)에 맞췄습니다.
"""

import argparse
import math
import os
import sys
import time

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from plantimg import split as sp  # noqa: E402


def _stamp_ellipse(mask, cy, cx, a, b, deg):
    """mask 에 타원(중심 cy, cx · 반축 a, b · 장축 각도 deg)을 그려 넣습니다."""
    reach = int(math.ceil(max(a, b))) + 2
    y0, y1 = max(int(cy) - reach, 0), min(int(cy) + reach + 1, mask.shape[0])
    x0, x1 = max(int(cx) - reach, 0), min(int(cx) + reach + 1, mask.shape[1])
    yy, xx = np.mgrid[y0:y1, x0:x1]
    t = math.radians(deg)
    u = (xx - cx) * math.cos(t) + (yy - cy) * math.sin(t)
    v = -(xx - cx) * math.sin(t) + (yy - cy) * math.cos(t)
    mask[y0:y1, x0:x1] |= (u / a) ** 2 + (v / b) ** 2 <= 1.0


def make_mask(height, width, n_grains, n_pairs, seed):
    """낟알 n_grains 개(그중 n_pairs 쌍은 맞닿게)를 격자 칸마다 하나(또는 한 쌍)씩 놓은 마스크.

    돌려주는 값: (mask, 덩어리 수). 덩어리 수 = n_grains - n_pairs 가 되도록 칸 사이는 띄웁니다.
    """
    rng = np.random.default_rng(seed)
    n_cells = n_grains - n_pairs
    cols = max(1, int(round(math.sqrt(n_cells * width / height))))
    rows = int(math.ceil(n_cells / cols))
    cell_h, cell_w = height / rows, width / cols
    room = min(cell_h, cell_w)
    # 칸 안에 한 쌍(끝과 끝으로 이어도)이 들어가도록 장축 반지름을 정합니다.
    a_max = min(90.0, (room - 24) / 4.0)
    if a_max < 12:
        raise SystemExit("영상에 비해 낟알이 너무 많습니다. --grains 를 줄이거나 영상을 키우십시오.")
    mask = np.zeros((height, width), dtype=bool)
    pair_cells = set(rng.choice(n_cells, size=n_pairs, replace=False).tolist())
    for cell in range(n_cells):
        r, c = divmod(cell, cols)
        cy = (r + 0.5) * cell_h + rng.uniform(-3, 3)
        cx = (c + 0.5) * cell_w + rng.uniform(-3, 3)
        a = rng.uniform(0.78, 1.0) * a_max
        b = a * rng.uniform(0.36, 0.48)
        if cell not in pair_cells:
            _stamp_ellipse(mask, cy, cx, a, b, rng.uniform(0, 180))
            continue
        # 맞닿은 한 쌍: 거울선(각도 phi)에 대해 대칭. tilt = 0 이면 끝과 끝, 90 이면 옆과 옆.
        phi = rng.uniform(0, 180)
        tilt = rng.choice([0.0, 25.0, 60.0, 90.0])
        overlap = rng.uniform(1.5, 7.0)
        t = math.radians(tilt)
        support = math.hypot(a * math.cos(t), b * math.sin(t))
        dist = support - overlap / 2.0
        ny, nx = math.cos(math.radians(phi)), -math.sin(math.radians(phi))
        normal_deg = math.degrees(math.atan2(ny, nx))
        for sign in (1, -1):
            _stamp_ellipse(mask, cy + sign * dist * ny, cx + sign * dist * nx, a, b,
                           normal_deg + sign * tilt)
    return mask, n_cells


def compare_with_port():
    """ImageJ 소스를 줄 단위로 옮긴 이식본(근사 거리 지도 포함)과 맞닿은 낟알의 넓이를 견줍니다.

    이식본은 tests/unit/test_split_imagej_port.py 에 있습니다. ImageJ 를 실제로 돌린 결과가 아니라
    소스를 파이썬으로 옮긴 것이므로, 이 비교는 'ImageJ 소스의 규칙'과의 차이를 보여 줍니다.
    """
    from scipy import ndimage as ndi
    from tests.unit import test_split_imagej_port as port

    def stamp(shape, items):
        m = np.zeros(shape, dtype=bool)
        for cy, cx, a, b, deg in items:
            _stamp_ellipse(m, cy, cx, a, b, deg)
        return m

    cases = {
        "끝과 끝, 2 px 겹침 (90x38)": stamp((100, 380), [(50.3, 100.2, 90, 38, 0), (50.3, 278.2, 90, 38, 0)]),
        "끝과 끝, 8 px 겹침 (90x38)": stamp((100, 380), [(50.3, 100.2, 90, 38, 0), (50.3, 272.2, 90, 38, 0)]),
        "옆과 옆, 4 px 겹침 (90x38)": stamp((170, 200), [(46.3, 100.2, 90, 38, 0), (118.3, 100.2, 90, 38, 0)]),
        "비스듬히, 4 px 겹침 (60x25)": stamp((190, 230), [(60.3, 70.2, 60, 25, 35), (128.0, 160.0, 60, 25, 35)]),
        "크기가 다른 두 알 (90x38, 60x25)": stamp((100, 330), [(50.3, 100.2, 90, 38, 0), (50.3, 244.2, 60, 25, 0)]),
        "세 알 한 줄 (60x25)": stamp((70, 380), [(35.2, 70.3, 60, 25, 0), (35.2, 186.3, 60, 25, 0),
                                             (35.2, 302.3, 60, 25, 0)]),
    }
    eight = np.ones((3, 3), dtype=int)
    worst = 0.0
    for name, m in cases.items():
        t0 = time.perf_counter()
        edm_ij = port.ij_make_float_edm(m)
        edm_exact = port.exact_edm(m)
        differing = int((edm_ij != edm_exact).sum())
        max_dev = float(np.abs(edm_ij - edm_exact).max())
        ref = port.ij_watershed_from_edm(m, edm_ij)[0]
        ref_lab, n_ref = ndi.label(ref, structure=eight)
        ref_areas = sorted(np.bincount(ref_lab.ravel())[1:].tolist(), reverse=True)
        labels, info = sp.split_touching_info(m)
        areas = sorted(np.bincount(labels.ravel())[1:].tolist(), reverse=True)
        if len(areas) == len(ref_areas):
            diff = max(abs(a - r) / r for a, r in zip(areas, ref_areas))
            worst = max(worst, diff)
            text = "넓이 차이 최대 %.3f %%" % (100 * diff)
        else:
            text = "조각 수가 다릅니다"
        print("%s: 이식본 %s / 우리 %s -> %s | 거리 지도가 다른 픽셀 %d개(최대 %.3f), "
              "픽셀 단위로 다른 곳 %d개 (%.0f초)"
              % (name, ref_areas, areas, text, differing, max_dev,
                 int(((labels > 0) != ref).sum()), time.perf_counter() - t0))
    print("이식본 대비 넓이 차이의 최댓값: %.3f %%" % (100 * worst))
    return 0


def main():
    parser = argparse.ArgumentParser(description="붙은 물체 분리의 속도를 잽니다.")
    parser.add_argument("--compare-port", action="store_true",
                        help="속도 대신, ImageJ 소스 이식본과 넓이를 견줍니다(느립니다)")
    parser.add_argument("--width", type=int, default=4960)
    parser.add_argument("--height", type=int, default=7016)
    parser.add_argument("--grains", type=int, default=300)
    parser.add_argument("--pairs", type=int, default=30)
    parser.add_argument("--repeat", type=int, default=3)
    parser.add_argument("--seed", type=int, default=20261207)
    args = parser.parse_args()
    if args.compare_port:
        return compare_with_port()

    t0 = time.perf_counter()
    mask, n_blobs = make_mask(args.height, args.width, args.grains, args.pairs, args.seed)
    print("마스크: %d x %d (가로 x 세로), 낟알 %d개(맞닿은 쌍 %d), 물체 픽셀 %d개, 만드는 데 %.2f초"
          % (args.width, args.height, args.grains, args.pairs, int(mask.sum()),
             time.perf_counter() - t0))

    times = []
    labels = info = None
    for _ in range(args.repeat):
        t0 = time.perf_counter()
        labels, info = sp.split_touching_info(mask)
        times.append(time.perf_counter() - t0)
    print("split_touching_info: " + ", ".join("%.2f초" % t for t in times)
          + "  (가장 빠른 것 %.2f초, 중앙값 %.2f초)" % (min(times), float(np.median(times))))

    t0 = time.perf_counter()
    plain, _ = sp._split(mask, check_cuts=False)
    print("끊는 선 확인을 끈 경우(ImageJ 규칙 + 선 되돌리기): %.2f초, 라벨 %d개"
          % (time.perf_counter() - t0, int(plain.max())))

    areas = np.bincount(labels.ravel())[1:]
    print("덩어리 %d개 -> 라벨 %d개 (기대: 덩어리 %d, 라벨 %d)"
          % (info["n_parents"], info["n_labels"], n_blobs, args.grains))
    print("분리로 생긴 라벨 %d개 (기대 %d), 경계선 픽셀 %d개, 되돌린 선 %d개"
          % (len(info["split_labels"]), 2 * args.pairs, info["n_line_pixels"],
             info["n_rejected_cuts"]))
    print("라벨 넓이: 최소 %d, 중앙값 %d, 최대 %d 픽셀"
          % (int(areas.min()), int(np.median(areas)), int(areas.max())))
    print("labels 자료형 %s, 크기 %.0f MB" % (labels.dtype, labels.nbytes / 1e6))
    try:
        import resource
        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        print("프로세스 최대 메모리(ru_maxrss): %.0f MB (마스크 만들기 포함)" % (peak / 1024.0))
    except ImportError:
        print("프로세스 최대 메모리: 이 운영체제에서는 재지 않았습니다(resource 모듈 없음).")

    ok = (info["n_parents"] == n_blobs and info["n_labels"] == args.grains
          and len(info["split_labels"]) == 2 * args.pairs)
    print("결과: " + ("기대한 개수와 같습니다." if ok else "기대한 개수와 다릅니다!"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
