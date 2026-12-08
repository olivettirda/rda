"""물체 분리(표본색 분류 등)의 속도와 메모리를 재는 스크립트입니다(pytest 가 아니라 따로 돌립니다).

600 dpi A4 스캔 한 장 크기(4960 x 7016 px)의 합성 영상(검정 배경, 낟알 모양 타원, 잡음)을
만들고, 범주 4개(배경·배유·배·심복백)로 classify_by_samples 를 돌려 걸린 시간과 최대 메모리를 적습니다.

쓰는 법(프로젝트 루트에서)
    python tools/bench_segment.py                                # 4960 x 7016
    python tools/bench_segment.py --width 9900 --height 14000    # 1200 dpi A4
    python tools/bench_segment.py --full                         # 자동 임계값·후처리·비율·평균 색까지
    python tools/bench_segment.py --workers 1                    # 스레드 하나로
    python tools/bench_segment.py --check-lab                    # rgb_to_lab 을 2^24 가지 색 전부에서 skimage 와 비교

최대 메모리는 프로세스 전체의 최고점(ru_maxrss)이라서 크기마다 따로 실행해야 합니다.
'영상을 만든 뒤'의 값과 '분류 뒤'의 값을 함께 적으므로 그 차이가 분류에 든 메모리입니다.
Windows 에는 resource 모듈이 없어서 그때는 메모리를 '잴 수 없음'으로 적습니다.
"""

import argparse
import os
import sys
import time

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from plantimg import ratio, segment  # noqa: E402
from plantimg.color import rgb_to_lab  # noqa: E402

COLORS = {
    "배경": (20, 20, 22),
    "배유": (190, 150, 90),
    "배": (235, 225, 200),
    "심복백": (225, 200, 150),
}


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


def format_mb(value):
    return "잴 수 없음" if value is None else "%.0f MB" % value


def make_scene(width, height, count, seed):
    """검정 배경에 낟알 모양 타원을 격자로 놓고(배와 심복백 포함) 잡음을 넣은 영상을 만듭니다."""
    rng = np.random.default_rng(seed)
    img = np.empty((height, width, 3), dtype=np.uint8)
    img[:] = COLORS["배경"]
    cols = max(1, int(round((count * width / height) ** 0.5)))
    rows = max(1, int(np.ceil(count / cols)))
    cell_w, cell_h = width / cols, height / rows
    long_r = int(0.36 * min(cell_w, cell_h))
    short_r = max(2, int(long_r * 0.47))
    placed = 0
    for gy in range(rows):
        for gx in range(cols):
            if placed >= count:
                break
            cx = int((gx + 0.5) * cell_w)
            cy = int((gy + 0.5) * cell_h)
            angle = float(rng.uniform(0, 180))
            rad = np.deg2rad(angle)
            cv2.ellipse(img, (cx, cy), (long_r, short_r), angle, 0, 360, COLORS["배유"], -1)
            ex = int(cx + 0.72 * long_r * np.cos(rad))
            ey = int(cy + 0.72 * long_r * np.sin(rad))
            cv2.ellipse(img, (ex, ey), (int(long_r * 0.22), int(short_r * 0.45)), angle, 0, 360, COLORS["배"], -1)
            cv2.ellipse(img, (cx, cy), (int(long_r * 0.35), int(short_r * 0.4)), angle, 0, 360, COLORS["심복백"], -1)
            placed += 1
    # 잡음(표준편차 3)은 512 x 512 조각을 되풀이해 넣습니다(큰 영상에서 난수 생성 시간을 줄이려는 것).
    tile = np.rint(rng.normal(0.0, 3.0, (512, 512, 3))).astype(np.int16)
    reps = width // 512 + 1
    strip = np.tile(tile, (1, reps, 1))[:, :width]
    for a in range(0, height, 512):
        b = min(a + 512, height)
        block = img[a:b].astype(np.int16)
        block += strip[: b - a]
        np.clip(block, 0, 255, out=block)
        img[a:b] = block
    return img, placed


def timed(label, func):
    start = time.perf_counter()
    out = func()
    elapsed = time.perf_counter() - start
    print("  %-34s %7.2f 초   최대 메모리 %s" % (label, elapsed, format_mb(peak_memory_mb())))
    return out


def check_lab():
    """rgb_to_lab(float32)을 2^24 가지 색 전부에서 skimage.color.rgb2lab(float64)과 견줍니다."""
    from skimage.color import rgb2lab

    g, b = np.meshgrid(np.arange(256, dtype=np.uint8), np.arange(256, dtype=np.uint8), indexing="ij")
    worst = np.zeros(3)
    for r in range(256):
        rgb = np.stack([np.full_like(g, r), g, b], axis=-1)
        diff = np.abs(rgb_to_lab(rgb).astype(np.float64) - rgb2lab(rgb))
        worst = np.maximum(worst, diff.reshape(-1, 3).max(axis=0))
    print("rgb_to_lab 과 skimage.color.rgb2lab 의 최대 차이(2^24 가지 색 전부)")
    print("  L* %.3g   a* %.3g   b* %.3g" % tuple(worst))


def main():
    parser = argparse.ArgumentParser(description="물체 분리의 속도와 메모리를 잽니다.")
    parser.add_argument("--width", type=int, default=4960)
    parser.add_argument("--height", type=int, default=7016)
    parser.add_argument("--count", type=int, default=300, help="낟알 수")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--workers", type=int, default=None, help="스레드 수(정하지 않으면 최대 4)")
    parser.add_argument("--repeat", type=int, default=1, help="classify_by_samples 를 되풀이하는 횟수")
    parser.add_argument("--full", action="store_true", help="자동 임계값·후처리·비율·평균 색까지 잽니다")
    parser.add_argument("--check-lab", action="store_true", help="Lab 변환을 skimage 와 견주고 끝냅니다")
    args = parser.parse_args()

    if args.check_lab:
        check_lab()
        return

    print("영상 %d x %d px (%.1f 백만 픽셀), 낟알 %d개, CPU %s개"
          % (args.width, args.height, args.width * args.height / 1e6, args.count, os.cpu_count()))
    img, placed = timed("영상 만들기", lambda: make_scene(args.width, args.height, args.count, args.seed))
    print("  영상 크기 %.0f MB, 놓은 낟알 %d개" % (img.nbytes / 1e6, placed))

    labels = names = None
    for _ in range(max(1, args.repeat)):
        labels, names = timed(
            "classify_by_samples(범주 4개)",
            lambda: segment.classify_by_samples(img, COLORS, workers=args.workers),
        )
    # 한 번에 np.bincount 하면 색인을 픽셀당 8바이트로 바꾸느라 메모리 최고점이 올라가므로 나눠 셉니다.
    counts = np.zeros(len(names), dtype=np.int64)
    for a in range(0, labels.shape[0], 64):
        counts += np.bincount(labels[a:a + 64].ravel(), minlength=len(names))
    print("  labels 자료형 %s, 크기 %.0f MB" % (labels.dtype, labels.nbytes / 1e6))
    print("  범주별 픽셀 수: " + ", ".join("%s %d" % (n, c) for n, c in zip(names, counts)))

    if not args.full:
        return

    mask = timed("mask_from_labels", lambda: segment.mask_from_labels(labels, names))
    mask = timed("postprocess(종자 기본값)", lambda: segment.postprocess(mask, **segment.POSTPROCESS_DEFAULTS["종자"]))
    count, objects = timed("물체 번호 붙이기(cv2, 8-연결)", lambda: cv2.connectedComponents(mask.view(np.uint8), connectivity=8, ltype=cv2.CV_32S))
    print("  물체 %d개" % (count - 1))
    del mask
    timed("category_ratios", lambda: ratio.category_ratios(labels, names, objects))
    timed("mean_color", lambda: ratio.mean_color(img, objects))
    del objects, labels
    _, info = timed("segment_auto(otsu)", lambda: segment.segment_auto(img, method="otsu"))
    print("  임계값 %.2f (칸 %d), 배경색 %s" % (info["threshold"], info["threshold_bin"], info["background_rgb"]))


if __name__ == "__main__":
    main()
