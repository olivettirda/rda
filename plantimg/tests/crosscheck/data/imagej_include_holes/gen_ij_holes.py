"""실제 ImageJ 1.54p 대조 자료 만들기(재현용 기록).

무작위 이진 영상 70장(종류 7가지 × 10장)을 만들고, 각 영상마다 16가지 조건
(Include holes 켬/끔 × Exclude on edges 켬/끔 × 최소 크기 0/12.5/50/200 px)을
manifest.tsv 로 적습니다. 그다음 PaBatch.java(ImageJ 1.54p ParticleAnalyzer)를 돌려
out_ij.tsv 를 만들고, 둘을 imagej_include_holes.npz 하나로 묶습니다.

2026-12-08 덧붙임: 영상마다 '영상 테두리에 닿은 8-연결 조각을 지운 영상'(sNNN_종류.pgm)도 만들어
Include holes 켬 + Exclude on edges 켬 × 최소 크기 4가지(280회)를 함께 돌립니다. npz 에는 strip_ 으로
시작하는 배열로 따로 넣습니다. 원래 70장·1120회의 배열은 바뀌지 않습니다(난수를 더 쓰지 않음).

    python gen_ij_holes.py masks          # 영상·manifest 만들기
    javac -cp ij-1.54p.jar PaBatch.java && java -Djava.awt.headless=true -cp ij-1.54p.jar:. PaBatch masks
    python gen_ij_holes.py pack           # npz 로 묶기
"""
import math, os, sys
import numpy as np
from scipy import ndimage

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "masks")
SEED = 20261208
KINDS = ("holes", "edge", "ring", "touch", "cut", "noise", "speck")
PER_KIND = 10
SHAPE = (160, 220)
MINS = ("0", "12.5", "50", "200")


def ell(shape, cx, cy, a, b, deg=0.0):
    yy, xx = np.mgrid[0:shape[0], 0:shape[1]]
    x = xx + 0.5 - cx; y = yy + 0.5 - cy
    t = math.radians(deg)
    u = x * math.cos(t) + y * math.sin(t); v = -x * math.sin(t) + y * math.cos(t)
    return (u / a) ** 2 + (v / b) ** 2 <= 1.0


def disc(shape, cx, cy, r):
    return ell(shape, cx, cy, r, r)


def scene(rng, kind, shape=SHAPE):
    m = np.zeros(shape, bool)
    H, W = shape
    for _ in range(int(rng.integers(2, 6))):
        a = float(rng.uniform(12, 45)); b = float(rng.uniform(8, min(a, 30)))
        cx = float(rng.uniform(-5, W + 5)) if kind == "edge" else float(rng.uniform(a, W - a))
        cy = float(rng.uniform(-5, H + 5)) if kind == "edge" else float(rng.uniform(b, H - b))
        deg = float(rng.uniform(0, 180))
        g = ell(shape, cx, cy, a, b, deg)
        if kind in ("holes", "edge", "touch", "cut"):
            for _h in range(int(rng.integers(0, 3))):
                r = float(rng.uniform(1.5, min(b * 0.7, 12)))
                hx = cx + float(rng.uniform(-0.4, 0.4)) * a; hy = cy + float(rng.uniform(-0.3, 0.3)) * b
                hole = disc(shape, hx, hy, r) & g
                g &= ~hole
                if rng.random() < 0.7:
                    rr = float(rng.uniform(0.5, max(0.6, r - 1.2)))
                    g |= disc(shape, hx + float(rng.uniform(-1, 1)), hy + float(rng.uniform(-1, 1)), rr) & hole
        if kind == "ring":
            ri = float(rng.uniform(0.3, 0.92)) * b
            g &= ~ell(shape, cx, cy, a - (b - ri), ri, deg)
            if rng.random() < 0.8:
                g |= ell(shape, cx, cy, max(1, (a - (b - ri)) * rng.uniform(0.1, 0.8)), max(1, ri * rng.uniform(0.1, 0.8)), deg)
            if rng.random() < 0.4:
                ri2 = ri * rng.uniform(0.2, 0.5)
                g &= ~disc(shape, cx, cy, ri2); g |= disc(shape, cx, cy, ri2 * rng.uniform(0, 0.6))
        m |= g
    if kind == "cut":
        for _ in range(int(rng.integers(1, 4))):
            x0, y0 = rng.uniform(0, W), rng.uniform(0, H)
            t = rng.uniform(0, math.pi); L = rng.uniform(20, 120)
            for s in np.linspace(-L / 2, L / 2, int(L * 3)):
                x = int(x0 + s * math.cos(t)); y = int(y0 + s * math.sin(t))
                if 0 <= x < W and 0 <= y < H:
                    m[y, x] = False
    if kind == "noise":
        z = ndimage.gaussian_filter(rng.random(shape), float(rng.uniform(1.0, 3.0)))
        m = z > np.quantile(z, float(rng.uniform(0.45, 0.7)))
    if kind == "speck":
        m |= rng.random(shape) < 0.01
    return m


def make_masks():
    os.makedirs(OUT, exist_ok=True)
    rng = np.random.default_rng(SEED)
    rows = []
    i = 0
    for rep in range(PER_KIND):
        for kind in KINDS:
            m = scene(rng, kind)
            fn = "m%03d_%s.pgm" % (i, kind)
            with open(os.path.join(OUT, fn), "wb") as f:
                f.write(b"P5\n%d %d\n255\n" % (m.shape[1], m.shape[0]))
                f.write((m.astype(np.uint8) * 255).tobytes())
            for h in (1, 0):
                for e in (0, 1):
                    for mn in MINS:
                        rows.append("%s|h%d|e%d|min%s\t%s\t%d\t%d\t%s\tinf" % (fn, h, e, mn, fn, h, e, mn))
            i += 1
    # 테두리 조각을 지운 영상(난수를 쓰지 않으므로 위 영상은 그대로입니다)
    for fn in sorted({r.split("\t")[1] for r in rows}):
        s = strip_edge(read_pgm(os.path.join(OUT, fn)))
        sfn = "s" + fn[1:]
        with open(os.path.join(OUT, sfn), "wb") as f:
            f.write(b"P5\n%d %d\n255\n" % (s.shape[1], s.shape[0]))
            f.write((s.astype(np.uint8) * 255).tobytes())
        for mn in MINS:
            rows.append("%s|h1|e1|min%s\t%s\t1\t1\t%s\tinf" % (sfn, mn, sfn, mn))
    with open(os.path.join(OUT, "manifest.tsv"), "w") as f:
        f.write("\n".join(rows) + "\n")
    print(len(rows), "runs on", i, "masks (+", i, "stripped)")


def strip_edge(m):
    """영상 테두리에 닿은 8-연결 조각을 지운 영상."""
    comp, n = ndimage.label(m, structure=np.ones((3, 3), bool))
    edge = np.unique(np.concatenate([comp[0], comp[-1], comp[:, 0], comp[:, -1]]))
    return m & ~np.isin(comp, edge[edge > 0])


def read_pgm(p):
    b = open(p, "rb").read()
    parts = b.split(maxsplit=4)
    w, h = int(parts[1]), int(parts[2])
    return np.frombuffer(parts[4][:w * h], np.uint8).reshape(h, w) > 0


def pack():
    man = [l.split("\t") for l in open(os.path.join(OUT, "manifest.tsv")).read().split("\n") if l]
    ij = {}
    for l in open(os.path.join(OUT, "out_ij.tsv")).read().split("\n"):
        if l:
            f = l.split("\t"); ij[f[0]] = [tuple(int(v) for v in x.split(",")) for x in f[1:]]
    strip_man = [r for r in man if r[1].startswith("s")]
    man = [r for r in man if r[1].startswith("m")]
    files = sorted({r[1] for r in man})
    masks = np.stack([read_pgm(os.path.join(OUT, fn)) for fn in files])
    runs_mask, runs_h, runs_e, runs_min, part_run, part_x, part_y, part_area = [], [], [], [], [], [], [], []
    for k, (name, fn, h, e, mn, mx) in enumerate(man):
        runs_mask.append(files.index(fn)); runs_h.append(int(h)); runs_e.append(int(e)); runs_min.append(float(mn))
        for (x, y, a) in ij[name]:
            part_run.append(k); part_x.append(x); part_y.append(y); part_area.append(a)
    # 테두리 조각을 지운 영상(sNNN)의 실행. strip_masks 의 k 번째는 masks 의 k 번째에서 만든 것입니다.
    strip_masks = np.stack([read_pgm(os.path.join(OUT, "s" + fn[1:])) for fn in files])
    s_mask, s_min, s_run, s_x, s_y, s_area = [], [], [], [], [], []
    for k, (name, fn, h, e, mn, mx) in enumerate(strip_man):
        assert h == "1" and e == "1"
        s_mask.append(files.index("m" + fn[1:])); s_min.append(float(mn))
        for (x, y, a) in ij[name]:
            s_run.append(k); s_x.append(x); s_y.append(y); s_area.append(a)
    np.savez_compressed(
        os.path.join(HERE, "imagej_include_holes.npz"),
        masks_packed=np.packbits(masks, axis=-1), shape=np.array(masks.shape),
        mask_names=np.array(files), run_mask=np.array(runs_mask, np.int16),
        run_include_holes=np.array(runs_h, np.int8), run_exclude_edges=np.array(runs_e, np.int8),
        run_min_px=np.array(runs_min), part_run=np.array(part_run, np.int32),
        part_xstart=np.array(part_x, np.int16), part_ystart=np.array(part_y, np.int16),
        part_area=np.array(part_area, np.int32), imagej_version=np.array("1.54p"),
        strip_masks_packed=np.packbits(strip_masks, axis=-1), strip_run_mask=np.array(s_mask, np.int16),
        strip_run_min_px=np.array(s_min), strip_part_run=np.array(s_run, np.int32),
        strip_part_xstart=np.array(s_x, np.int16), strip_part_ystart=np.array(s_y, np.int16),
        strip_part_area=np.array(s_area, np.int32))
    print("packed", masks.shape, len(man), "runs", len(part_run), "particles;",
          len(strip_man), "stripped runs", len(s_run), "particles")


if __name__ == "__main__":
    {"masks": make_masks, "pack": pack}[sys.argv[1]]()
