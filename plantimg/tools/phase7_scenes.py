"""Phase 7(일괄 처리) 합성 사진 폴더 도구(DESIGN_P7 7.1·8장).

시험(tests/unit/batch_scenes.py)과 재기 도구(tools/phase7_bench.py)가 함께 씁니다. 실제 사진이 아니라 합성 사진입니다.

    python tools/phase7_scenes.py <상위 폴더> [--n 100] [--size 240x320] [--no-extras]

make_folder(base, n=100, …) 가 만드는 것(폴더 이름에 한글·공백·소괄호·대괄호를 넣음):

    <base>/벼 사진 (합성) 2026/현미 [일괄] 폴더/
        현미 (001).png … 현미 (100).png   어두운 바탕에 밝은 타원 낟알 6개, 600 dpi(pHYs)
        깨진 사진.png                       PNG 머리 8바이트 + 난수 바이트(읽기 실패)
        빈 사진 (0바이트).png               0바이트(읽기 실패)
        빈 사진 (물체 없음).png             바탕만 있는 정상 사진(실패가 아님, 물체 0개)
        메모.txt                            사진이 아님(열지 않음)

사진 쓰기는 plantimg.api.write_image 로만 합니다. PNG 에는 write_image 가 해상도를 적지 못하므로(TIFF 만 지원),
쓴 뒤 해상도 청크(pHYs)를 끼워 넣습니다(tools/phase3_qa.py 의 _add_png_dpi 와 같은 방법).
"""

import argparse
import json
import os
import struct
import sys
import zlib

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import cv2  # noqa: E402

from plantimg.api import write_image  # noqa: E402

FOLDER_PARTS = ("벼 사진 (합성) 2026", "현미 [일괄] 폴더")
PHOTO_NAME = "현미 (%03d).png"
BROKEN_NAME = "깨진 사진.png"
ZERO_NAME = "빈 사진 (0바이트).png"
EMPTY_NAME = "빈 사진 (물체 없음).png"
MEMO_NAME = "메모.txt"
BACKGROUND = 28                 # 바탕 밝기(0~255)
GRAIN = (236, 226, 196)         # 낟알 색(RGB)
GRAINS_PER_PHOTO = 6
DEFAULT_DPI = 600
DEFAULT_SIZE = (240, 320)       # (세로, 가로)


def _png_chunk(kind, data):
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)


def add_png_dpi(path, dpi):
    """write_image 로 쓴 PNG 의 IHDR 바로 뒤에 해상도(pHYs, 미터당 픽셀 수) 청크를 끼워 넣습니다."""
    with open(path, "rb") as f:
        data = f.read()
    if data[:8] != b"\x89PNG\r\n\x1a\n" or data[12:16] != b"IHDR":
        raise RuntimeError("PNG 머리가 예상과 다릅니다: %s" % path)
    end = 8 + 8 + 13 + 4
    ppm = int(round(dpi / 0.0254))
    with open(path, "wb") as f:
        f.write(data[:end] + _png_chunk(b"pHYs", struct.pack(">IIB", ppm, ppm, 1)) + data[end:])


def grain_photo(index, size=DEFAULT_SIZE, grains=GRAINS_PER_PHOTO, seed=7):
    """index 번째 사진의 RGB 배열. 난수 씨앗이 정해져 있어 같은 index 면 같은 사진입니다.

    낟알은 칸(2줄 × 3칸)마다 하나씩 두어 서로 닿지 않고 테두리에도 닿지 않습니다. 사진마다 자리·크기·기울기가 다릅니다."""
    h, w = int(size[0]), int(size[1])
    rng = np.random.default_rng(seed * 100003 + int(index))
    rgb = np.full((h, w, 3), BACKGROUND, np.uint8)
    rows, cols = 2, 3
    cell_h, cell_w = h / rows, w / cols
    k = 0
    for r in range(rows):
        for c in range(cols):
            if k >= grains:
                break
            k += 1
            major = cell_w * rng.uniform(0.26, 0.36)
            minor = major * rng.uniform(0.42, 0.6)
            cy = (r + 0.5) * cell_h + rng.uniform(-0.08, 0.08) * cell_h
            cx = (c + 0.5) * cell_w + rng.uniform(-0.08, 0.08) * cell_w
            angle = float(rng.uniform(0, 180))
            cv2.ellipse(rgb, (int(round(cx)), int(round(cy))), (max(2, int(round(major))), max(1, int(round(minor)))),
                        angle, 0, 360, GRAIN, thickness=-1, lineType=cv2.LINE_8)
    return rgb


def folder_path(base):
    return os.path.join(str(base), *FOLDER_PARTS)


def make_folder(base, n=100, size=DEFAULT_SIZE, extras=True, no_dpi=(), dpi=DEFAULT_DPI, seed=7, start=1,
                folder=None):
    """합성 사진 폴더를 만들고 정보 dict 를 돌려줍니다.

    n        : 낟알 사진 장수(현미 (001).png … )
    size     : (세로, 가로) px
    extras   : 참이면 깨진 사진·0바이트·물체 없음·메모를 함께 둠
    no_dpi   : 해상도를 적지 않을 사진 번호(1부터)의 모음(단위 섞임 시험용)
    folder   : 주면 그 폴더에 만듦(기본은 base 아래 FOLDER_PARTS)
    돌려주는 값: {'folder', 'photos': [이름…], 'broken': [이름…], 'empty': 이름 또는 None, 'memo': 이름 또는 None,
                 'no_dpi': [이름…]}
    """
    out_dir = folder if folder is not None else folder_path(base)
    os.makedirs(out_dir, exist_ok=True)
    no_dpi = set(no_dpi)
    photos, plain = [], []
    for i in range(start, start + n):
        name = PHOTO_NAME % i
        path = os.path.join(out_dir, name)
        write_image(path, grain_photo(i, size=size, seed=seed))
        if i in no_dpi:
            plain.append(name)
        else:
            add_png_dpi(path, dpi)
        photos.append(name)
    info = {"folder": out_dir, "photos": photos, "broken": [], "empty": None, "memo": None, "no_dpi": plain}
    if extras:
        rng = np.random.default_rng(seed)
        with open(os.path.join(out_dir, BROKEN_NAME), "wb") as f:
            f.write(b"\x89PNG\r\n\x1a\n" + rng.integers(0, 256, 4096, dtype=np.uint8).tobytes())
        open(os.path.join(out_dir, ZERO_NAME), "wb").close()
        empty = os.path.join(out_dir, EMPTY_NAME)
        write_image(empty, np.full((int(size[0]), int(size[1]), 3), BACKGROUND, np.uint8))
        add_png_dpi(empty, dpi)
        with open(os.path.join(out_dir, MEMO_NAME), "w", encoding="utf-8") as f:
            f.write("이 폴더의 사진은 tools/phase7_scenes.py 가 만든 합성 사진입니다.\n")
        info.update(broken=[BROKEN_NAME, ZERO_NAME], empty=EMPTY_NAME, memo=MEMO_NAME)
    return info


def main(argv=None):
    ap = argparse.ArgumentParser(description="Phase 7 합성 사진 폴더를 만듭니다.")
    ap.add_argument("base")
    ap.add_argument("--n", type=int, default=100)
    ap.add_argument("--size", default="%dx%d" % DEFAULT_SIZE, help="세로x가로(px)")
    ap.add_argument("--no-extras", action="store_true")
    args = ap.parse_args(argv)
    h, w = (int(v) for v in args.size.lower().split("x"))
    info = make_folder(args.base, n=args.n, size=(h, w), extras=not args.no_extras)
    print(json.dumps(info, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
