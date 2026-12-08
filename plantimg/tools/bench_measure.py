"""measure_objects 의 속도와 메모리를 재는 스크립트입니다(pytest 가 아니라 따로 돌립니다).

600 dpi A4 스캔 한 장 크기(4960 x 7016 px)의 빈 마스크에 낟알 모양(약 150 x 70 px 타원,
방향은 제각각, 서로 닿지 않음) 300개를 놓고 measure_objects 에 걸리는 시간을 잽니다.

쓰는 법(프로젝트 루트에서)
    python tools/bench_measure.py                 # 600 dpi A4, 낟알 300개
    python tools/bench_measure.py --scale 2       # 같은 장면을 1200 dpi 로(9920 x 14032 px)
    python tools/bench_measure.py --width 9900 --height 14000 --grain-scale 2

최대 메모리는 프로세스 전체의 최고점(ru_maxrss)이라서, 크기마다 따로 실행해야 합니다.
Windows 에는 resource 모듈이 없어서 그때는 메모리를 '잴 수 없음'으로 적습니다.
"""

import argparse
import math
import os
import sys
import time

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from plantimg.measure import label_objects, measure_labels, measure_objects  # noqa: E402


def peak_memory_mb():
    """지금까지의 최대 메모리(MB). 잴 수 없으면 None 입니다."""
    try:
        import resource
    except ImportError:
        return None
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    if sys.platform == "darwin":
        return peak / (1024 * 1024)     # macOS 는 바이트 단위
    return peak / 1024                  # Linux 는 킬로바이트 단위


def make_grain_mask(width, height, count, long_px, short_px, seed):
    """낟알 모양 타원을 격자 칸마다 하나씩 놓은 bool 마스크를 만듭니다.

    칸 안에서 위치를 조금씩 흔들고 방향은 무작위로 줍니다. 타원이 칸 밖으로 나가지 않게
    해서 서로 닿지 않습니다. 돌려주는 값: (마스크, 실제로 놓은 개수)
    """
    rng = np.random.default_rng(seed)
    cols = max(1, int(round(math.sqrt(count * width / height))))
    rows = int(math.ceil(count / cols))
    cell_w = width / cols
    cell_h = height / rows
    half = long_px * 0.5 * 1.15 + 2                 # 가장 긴 반지름 + 여유
    if cell_w < 2 * half + 2 or cell_h < 2 * half + 2:
        raise SystemExit(
            "칸(%.0f x %.0f px)이 낟알(%d px)보다 작습니다. 개수를 줄이거나 영상을 키워 주십시오."
            % (cell_w, cell_h, long_px)
        )
    mask = np.zeros((height, width), dtype=bool)
    placed = 0
    for k in range(count):
        r, c = divmod(k, cols)
        semi_a = long_px * 0.5 * rng.uniform(0.85, 1.15)
        semi_b = short_px * 0.5 * rng.uniform(0.85, 1.15)
        theta = rng.uniform(0, math.pi)
        cx = c * cell_w + rng.uniform(half, cell_w - half)
        cy = r * cell_h + rng.uniform(half, cell_h - half)
        x0 = max(0, int(cx - half))
        x1 = min(width, int(cx + half) + 1)
        y0 = max(0, int(cy - half))
        y1 = min(height, int(cy + half) + 1)
        yy, xx = np.mgrid[y0:y1, x0:x1]
        dx = xx + 0.5 - cx
        dy = yy + 0.5 - cy
        u = dx * math.cos(theta) + dy * math.sin(theta)
        v = -dx * math.sin(theta) + dy * math.cos(theta)
        mask[y0:y1, x0:x1] |= (u / semi_a) ** 2 + (v / semi_b) ** 2 <= 1.0
        placed += 1
    return mask, placed


def main():
    parser = argparse.ArgumentParser(description="measure_objects 속도·메모리 측정")
    parser.add_argument("--width", type=int, default=4960, help="영상 폭(px). 기본 600 dpi A4")
    parser.add_argument("--height", type=int, default=7016, help="영상 높이(px)")
    parser.add_argument("--count", type=int, default=300, help="낟알 개수")
    parser.add_argument("--grain-long", type=float, default=150.0, help="낟알 긴 지름(px)")
    parser.add_argument("--grain-short", type=float, default=70.0, help="낟알 짧은 지름(px)")
    parser.add_argument("--scale", type=float, default=1.0,
                        help="영상과 낟알을 함께 키우는 배율(2 이면 1200 dpi)")
    parser.add_argument("--grain-scale", type=float, default=1.0, help="낟알만 키우는 배율")
    parser.add_argument("--repeat", type=int, default=3, help="되풀이 횟수(가장 빠른 값을 적습니다)")
    parser.add_argument("--seed", type=int, default=1)
    args = parser.parse_args()

    width = int(round(args.width * args.scale))
    height = int(round(args.height * args.scale))
    long_px = args.grain_long * args.scale * args.grain_scale
    short_px = args.grain_short * args.scale * args.grain_scale

    t0 = time.perf_counter()
    mask, placed = make_grain_mask(width, height, args.count, long_px, short_px, args.seed)
    t_make = time.perf_counter() - t0
    mem_before = peak_memory_mb()
    print("마스크: %d x %d px (%.1f 백만 픽셀), 낟알 %d개(약 %.0f x %.0f px), 만드는 데 %.2f초"
          % (width, height, width * height / 1e6, placed, long_px, short_px, t_make))
    print("물체 픽셀 비율: %.2f %%" % (100.0 * np.count_nonzero(mask) / mask.size))

    times = []
    rows = None
    for _ in range(max(1, args.repeat)):
        t0 = time.perf_counter()
        rows = measure_objects(mask, mm_per_px=25.4 / 600 / args.scale)
        times.append(time.perf_counter() - t0)
    mem_after = peak_memory_mb()
    print("measure_objects: 가장 빠른 값 %.3f초, 각 회 %s"
          % (min(times), ", ".join("%.3f" % t for t in times)))
    print("잰 물체 수: %d (놓은 개수 %d)" % (len(rows), placed))

    # 단계별 시간(번호 붙이기 / 재기)
    t0 = time.perf_counter()
    labels = label_objects(mask)
    t_label = time.perf_counter() - t0
    t0 = time.perf_counter()
    rows2 = measure_labels(labels, mm_per_px=25.4 / 600 / args.scale)
    t_measure = time.perf_counter() - t0
    print("단계별: label_objects %.3f초, measure_labels %.3f초(연결 확인 포함)" % (t_label, t_measure))
    print("measure_objects 와 label_objects + measure_labels 의 결과가 같은가: %s" % (rows == rows2))
    del labels

    # 경계 상자로 잘라 재는 것이 값을 바꾸지 않는지: 몇 개를 골라 영상 전체에서 그 물체만 남겨 다시 잽니다.
    if rows and mask.size <= 40_000_000:
        lab = label_objects(mask)
        picks = sorted(set([1, len(rows) // 2 + 1, len(rows)]))
        same = True
        for label in picks:
            alone = measure_objects(lab == label, mm_per_px=25.4 / 600 / args.scale)
            expected = dict(alone[0])
            expected["Label"] = label
            same = same and (expected == rows[label - 1])
        print("물체 %s 를 혼자 남겨 다시 잰 값과 같은가: %s" % (picks, same))
        del lab

    if rows:
        major = np.array([r["Major"] for r in rows])
        minor = np.array([r["Minor"] for r in rows])
        print("Major 중앙값 %.3f mm, Minor 중앙값 %.3f mm, 장폭비(타원) 중앙값 %.3f"
              % (np.median(major), np.median(minor), np.median(major / minor)))
    if mem_after is None:
        print("최대 메모리: 이 운영체제에서는 잴 수 없습니다.")
    else:
        print("최대 메모리(프로세스 전체 최고점): 마스크를 만든 뒤 %.0f MB → 측정 뒤 %.0f MB"
              % (mem_before, mem_after))
        print("(마스크 자체가 %.0f MB 입니다)" % (mask.nbytes / 1e6))


if __name__ == "__main__":
    main()
