"""까락·지경 제거 시험(tests/unit/test_pipeline_thin.py)이 함께 쓰는 합성 장면과 결과 지문(SHA-256).

모두 합성 장면입니다(실제 사진이 아닙니다). pytest 가 모으는 시험 파일이 아니라 도움 모듈입니다.

지문(fingerprint)
    separate_objects·analyze_image 의 결과를 부분마다(라벨 영상, rows, counts, conditions, warnings, objects, excluded,
    나머지) SHA-256 으로 줄인 것입니다. 실수는 float.hex() 로 적어 마지막 비트까지 견줍니다. dict 는 키 순서를 그대로
    두고 줄이므로 기존 키의 순서가 바뀌어도 지문이 달라집니다. 다음은 지문에 넣지 않습니다.
    - timings_s(실행마다 다름), conditions['versions'](판 번호를 올리면 바뀜).
    - SG 2단계에서 새로 더한 키(NEW_COUNT_KEYS, NEW_CONDITION_KEYS). 바탕 커밋에는 없는 키라서, 기존 키의 값과
      순서만 견주려고 뺍니다. 새 키의 값은 test_pipeline_thin.py 가 따로 봅니다.
    - SG 3단계에서 analyze_image 결과에 더한 키(NEW_RESULT_KEYS: 'sg_rows'). 같은 까닭으로 뺍니다. 값은
      tests/unit/test_export_sg.py 가 따로 봅니다.
    - Phase 10(2026-12-22)의 뺄 물체 후보 표시(objects 의 flags 'odd_shape'·'short_piece')와 그 알림
      ('odd_shape_objects'·'short_pieces', warnings 와 conditions['warnings']). 같은 까닭으로 뺍니다(without_phase10_result).
      표시와 알림은 tests/unit/test_pipeline_object_marks.py 가 따로 봅니다. 내보내기 지문(export_sg_scenes·
      export_p5_scenes·export_sg_mixed_scenes)은 분석조건.json 에서 같은 알림을 뺍니다(without_phase10_json).

바탕 지문 만들기(한 번만. 결과는 tests/unit/data/pipeline_thin_base.json 에 고정합니다)
    <파이썬> tests/unit/thin_scenes.py <plantimg 가 든 저장소 뿌리> <나올 json>
    저장소 뿌리를 sys.path 맨 앞에 넣고 그 plantimg 와 그 tools/ 의 장면 도구로 지문을 냅니다. 2026-12-10 에 바탕 커밋
    3bf6b07(SG 2단계 앞)을 git worktree 로 따로 꺼내 이 명령으로 만들었습니다.
"""

import hashlib
import importlib.util
import json
import math
import os
import sys

import numpy as np

# SG 2단계(까락·지경 제거)에서 더한 키. 바탕 커밋의 결과에는 없습니다.
NEW_COUNT_KEYS = ("thin_removed_px", "thin_removed_pieces")
NEW_CONDITION_KEYS = ("thin_iterations", "thin_kernel", "thin_removed_width_px", "thin_removed_width_mm")
# SG 3단계(SG 값)에서 analyze_image 결과에 더한 키. 바탕 커밋의 결과에는 없습니다.
NEW_RESULT_KEYS = ("sg_rows",)

# Phase 10(2026-12-22, docs/SPEC.md 5.6)에서 더한 물체 표시와 알림 code. 바탕 커밋의 결과에는 없습니다.
PHASE10_FLAGS = ("odd_shape", "short_piece")
PHASE10_CODES = ("odd_shape_objects", "short_pieces")

S600 = 25.4 / 600
RECIPES = ("종자", "잎", "줄기 단면")


def without_phase10_warnings(warnings):
    """경고 목록(dict 의 목록)에서 Phase 10 알림을 뺀 새 목록."""
    return [w for w in warnings if not (isinstance(w, dict) and w.get("code") in PHASE10_CODES)]


def without_phase10_result(res):
    """analyze_image·separate_objects 결과에서 Phase 10 표시와 알림을 뺀 사본(얕은 사본. res 는 바꾸지 않음)."""
    out = dict(res)
    if isinstance(out.get("objects"), list):
        out["objects"] = [dict(o, flags=[f for f in o["flags"] if f not in PHASE10_FLAGS])
                          if isinstance(o, dict) and "flags" in o else o for o in out["objects"]]
    if isinstance(out.get("warnings"), list):
        out["warnings"] = without_phase10_warnings(out["warnings"])
    cond = out.get("conditions")
    if isinstance(cond, dict) and isinstance(cond.get("warnings"), list):
        out["conditions"] = dict(cond, warnings=without_phase10_warnings(cond["warnings"]))
    return out


def without_phase10_json(d):
    """분석조건.json(dict)에서 Phase 10 알림(images[].warnings, images[].conditions.warnings)을 뺀 사본."""
    out = dict(d)
    images = []
    for im in d.get("images") or []:
        im = dict(im)
        if isinstance(im.get("warnings"), list):
            im["warnings"] = without_phase10_warnings(im["warnings"])
        cond = im.get("conditions")
        if isinstance(cond, dict) and isinstance(cond.get("warnings"), list):
            im["conditions"] = dict(cond, warnings=without_phase10_warnings(cond["warnings"]))
        images.append(im)
    if "images" in d:
        out["images"] = images
    return out


# ---------------------------------------------------------------------------
# 합성 정조 장면(SG 명세 검토 때 쓴 장면과 같은 식. 600 dpi 로 보는 크기)
# ---------------------------------------------------------------------------

def _uv(h, w, cx, cy, ang, y0=0, x0=0):
    yy, xx = np.mgrid[y0:y0 + h, x0:x0 + w].astype(np.float64)
    th = np.deg2rad(ang)
    dx, dy = xx - cx, yy - cy
    return dx * np.cos(th) + dy * np.sin(th), -dx * np.sin(th) + dy * np.cos(th)


def _in_box(shape, cx, cy, reach, inside):
    """inside(u, v) 를 (cx, cy) 둘레 reach 안의 상자에서만 계산해 shape 크기의 bool 영상에 넣습니다.

    상자 밖은 inside 가 늘 거짓인 곳입니다(reach 를 넉넉히 줍니다). 좌표 값은 영상 전체로 계산할 때와 같아
    결과가 비트까지 같습니다(빠르게 하려는 것뿐입니다)."""
    h, w = shape
    y0, y1 = max(int(math.floor(cy - reach)), 0), min(int(math.ceil(cy + reach)) + 1, h)
    x0, x1 = max(int(math.floor(cx - reach)), 0), min(int(math.ceil(cx + reach)) + 1, w)
    out = np.zeros(shape, bool)
    if y1 > y0 and x1 > x0:
        out[y0:y1, x0:x1] = inside(y1 - y0, x1 - x0, y0, x0)
    return out


def ellipse(shape, cx, cy, a, b, ang):
    def inside(h, w, y0, x0):
        u, v = _uv(h, w, cx, cy, ang, y0, x0)
        return (u / a) ** 2 + (v / b) ** 2 <= 1.0
    return _in_box(shape, cx, cy, max(a, b) + 2.0, inside)


def lens(shape, cx, cy, a, b, ang):
    """양 끝이 뾰족한 낟알 모양(추가 명세 8장의 lens 와 같은 식)."""
    def inside(h, w, y0, x0):
        u, v = _uv(h, w, cx, cy, ang, y0, x0)
        t = u / a
        return (np.abs(t) <= 1.0) & (np.abs(v) <= b * (1.0 - t ** 2))
    return _in_box(shape, cx, cy, a + b + 2.0, inside)


def awned(shape, cx, cy, a, b, ang, awn_len=60.0, awn_w=3.0, ped_len=10.0, ped_w=7.0):
    """뾰족한 낟알 + 까락(폭 awn_w, 길이 awn_len) + 지경 토막(폭 ped_w, 길이 ped_len). 추가 명세 8장의 awned 와 같은 식."""
    def inside(h, w, y0, x0):
        u, v = _uv(h, w, cx, cy, ang, y0, x0)
        t = u / a
        body = (np.abs(t) <= 1.0) & (np.abs(v) <= b * (1.0 - t ** 2))
        awn = (u >= a - 6.0) & (u <= a + awn_len) & (np.abs(v) <= awn_w / 2.0)
        ped = (u <= -a + 6.0) & (u >= -a - ped_len) & (np.abs(v) <= ped_w / 2.0)
        return body | awn | ped
    return _in_box(shape, cx, cy, a + max(awn_len, ped_len) + b + awn_w + ped_w + 2.0, inside)


def disc(shape, cx, cy, r):
    return ellipse(shape, cx, cy, r, r, 0.0)


def paddy_scene(seed=1209, with_band=False):
    """합성 정조 장면(1200 × 1800, 600 dpi 로 봄). 돌려주는 값: (mask, info dict).

    칸마다 하나씩
      혼자 놓인 까락 낟알 12개(15도 간격). 그 가운데 셋에 반사광 구멍(가운데 하나, 옆구리 가장자리 근처 둘)
      A  까락이 이웃 낟알 옆구리에 닿은 쌍(까락으로만 이어짐)
      B  옆구리로 3 px 겹친 쌍
      C  세 알이 맞닿아 가운데 틈이 생긴 묶음
      D  사진 왼쪽 테두리에 닿은 낟알 + 그 낟알과 옆구리로 맞닿은 안쪽 낟알
      E  잡티(반지름 1~3 px) 여럿
      F  고리(바깥 60, 안 40) 안에 든 작은 낟알
      그리고 둥근 끝 낟알 둘(하나에 반사광 구멍), 까락 낟알 하나.
    with_band: 네 변에 폭 12 px 의 밝은 띠(검증 G-01 의 장면).
    """
    rng = np.random.default_rng(seed)
    cell = 300
    cols, rows = 6, 4
    h, w = rows * cell, cols * cell
    shape = (h, w)
    m = np.zeros(shape, bool)
    info = {"singles": [], "holes": []}

    def centre(c, r):
        return cell * c + cell / 2 + 0.2, cell * r + cell / 2 - 0.3

    k = 0
    for r in range(2):
        for c in range(6):
            cx, cy = centre(c, r)
            ang = 15 * k
            m |= awned(shape, cx, cy, 86, 39, ang, awn_len=45.0)
            info["singles"].append((cx, cy, ang))
            k += 1
    for idx, off in ((0, 0.0), (3, 39 - 4 - 5), (7, 39 - 3 - 5)):
        cx, cy, ang = info["singles"][idx]
        th = math.radians(ang)
        hx, hy = cx - off * math.sin(th), cy + off * math.cos(th)
        m &= ~disc(shape, hx, hy, 5.0)
        info["holes"].append((idx, hx, hy, off))
    cx, cy = centre(0, 2)
    m |= awned(shape, cx - 60, cy + 60, 70, 32, 300, awn_len=70.0)
    m |= lens(shape, cx + 40, cy - 78, 70, 32, 20)
    cx, cy = centre(1, 2)
    m |= ellipse(shape, cx - 29.5, cy, 31, 58, 0) | ellipse(shape, cx + 29.5, cy, 31, 58, 0)
    cx, cy = centre(2, 2)
    for i in range(3):
        a = math.radians(90 + 120 * i)
        m |= disc(shape, cx + 52 * math.cos(a), cy + 52 * math.sin(a), 46)
    cy = cell * 3 + cell / 2
    m |= ellipse(shape, 20.0, cy, 58, 31, 0) | ellipse(shape, 20.0 + 58 + 56, cy, 58, 31, 0)
    cx, cy = centre(3, 2)
    for _ in range(12):
        m |= disc(shape, cx + rng.uniform(-90, 90), cy + rng.uniform(-90, 90), rng.uniform(1.0, 3.0))
    cx, cy = centre(4, 2)
    m |= disc(shape, cx, cy, 60) & ~disc(shape, cx, cy, 40)
    m |= ellipse(shape, cx, cy, 20, 12, 30)
    cx, cy = centre(5, 2)
    m |= ellipse(shape, cx, cy, 58, 31, 40)
    cx, cy = centre(3, 3)
    m |= ellipse(shape, cx, cy, 58, 31, 100)
    m &= ~disc(shape, cx + 10, cy, 5)
    cx, cy = centre(4, 3)
    m |= awned(shape, cx, cy, 86, 39, 135, awn_len=45.0)
    if with_band:
        band = np.zeros(shape, bool)
        band[:12] = band[-12:] = True
        band[:, :12] = band[:, -12:] = True
        m |= band
    return m, info


def to_rgb(mask, seed=7, blur=0.0):
    """마스크를 검정 배경 위 밝은 낟알 색 사진으로 바꿉니다(잡음 ±3). blur > 0 이면 테두리를 흐립니다."""
    import cv2
    rng = np.random.default_rng(seed)
    img = np.empty(mask.shape + (3,), np.float32)
    img[...] = (10, 10, 12)
    img[mask] = (196, 160, 104)
    if blur > 0:
        img = cv2.GaussianBlur(img, (0, 0), blur)
    img += rng.integers(-3, 4, size=img.shape)
    return np.clip(np.rint(img), 0, 255).astype(np.uint8)


# 표본색 분류 장면의 표본색(배경, 낟알, 그리고 흐린 테두리의 중간색이 갈 수 있는 제삼의 범주)
PADDY_SAMPLES = {"배경": (10, 10, 12), "낟알": (196, 160, 104), "어두운 부분": (110, 88, 60)}


# ---------------------------------------------------------------------------
# 지문
# ---------------------------------------------------------------------------

def _canon(x):
    if isinstance(x, dict):
        return [[str(k), _canon(v)] for k, v in x.items()]         # 키 순서를 그대로 둡니다
    if isinstance(x, (list, tuple)):
        return [_canon(v) for v in x]
    if isinstance(x, np.ndarray):
        a = np.ascontiguousarray(x)
        return {"ndarray": hashlib.sha256(a.tobytes()).hexdigest(), "dtype": str(a.dtype), "shape": list(a.shape)}
    if isinstance(x, (bool, np.bool_)):
        return bool(x)
    if isinstance(x, (int, np.integer)):
        return int(x)
    if isinstance(x, (float, np.floating)):
        return "f:" + float(x).hex()
    if x is None or isinstance(x, str):
        return x
    raise TypeError("지문에 넣을 수 없는 값입니다: %r" % (type(x),))


def _sha(x):
    text = json.dumps(_canon(x), ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _without(d, keys):
    return {k: v for k, v in d.items() if k not in keys}


PARTS = ("labels", "rows", "counts", "conditions", "warnings", "objects", "excluded", "other")


def fingerprint(res):
    """결과 dict(separate_objects 나 analyze_image)의 부분별 지문. 돌려주는 값: {부분 이름: SHA-256 16진 글}."""
    res = without_phase10_result(res)
    cond = dict(res["conditions"])
    if "objects" in cond and isinstance(cond["objects"], dict):           # analyze_image
        cond.pop("versions", None)
        cond["objects"] = _without(cond["objects"], NEW_CONDITION_KEYS)
    else:                                                                  # separate_objects
        cond = _without(cond, NEW_CONDITION_KEYS)
    known = {"labels", "rows", "counts", "conditions", "warnings", "objects", "excluded", "timings_s"}
    other = {k: v for k, v in res.items() if k not in known and k not in NEW_RESULT_KEYS}
    return {
        "labels": _sha(res["labels"]),
        "rows": _sha(res.get("rows")),
        "counts": _sha(_without(res["counts"], NEW_COUNT_KEYS)),
        "conditions": _sha(cond),
        "warnings": _sha(res["warnings"]),
        "objects": _sha(res["objects"]),
        "excluded": _sha(res["excluded"]),
        "other": _sha(other),
    }


# ---------------------------------------------------------------------------
# 장면과 조합
# ---------------------------------------------------------------------------

def _tool(root, name):
    spec = importlib.util.spec_from_file_location("thin_scenes_" + name, os.path.join(root, "tools", name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def scenes(root):
    """(이름, 종류, 값) 목록. 종류 'rgb' 는 analyze_image(자동 임계값)에, 'mask' 는 separate_objects 에 넣습니다.

    'samples' 는 표본색 분류 장면입니다(흐린 테두리 경고가 나오게 흐린 정조 장면).
    사방 띠 장면은 마스크로만 넣습니다(분리를 켜면 한 번에 3초쯤 걸려 시험 시간을 줄이려는 것입니다)."""
    p3 = _tool(root, "phase3_qa")
    p4 = _tool(root, "phase4_scenes")
    paddy, _ = paddy_scene()
    band, _ = paddy_scene(with_band=True)
    return [
        ("현미 스캔(phase3)", "rgb", p3.make_seed_scan()[0]),
        ("잎(phase3)", "rgb", p3.make_leaf_scan()[0]),
        ("줄기 단면(phase3)", "rgb", p3.make_stem_section()[0]),
        ("세 원(phase4)", "rgb", p4.make_three_discs()),
        ("잡티 셋(phase4)", "rgb", p4.make_specks()),
        ("정조 장면", "rgb", to_rgb(paddy)),
        ("정조 장면", "mask", paddy),
        ("정조 장면+사방 띠", "mask", band),
        ("흐린 정조 장면", "samples", to_rgb(paddy, blur=1.5)),
    ]


def cases(root, extra=None):
    """(사례 이름, 결과를 내는 함수) 를 차례로 냅니다. extra 는 settings 에 더할 값(예: {'thin_iterations': 0})."""
    from plantimg.pipeline import analyze_image, separate_objects

    for name, kind, value in scenes(root):
        recipes = ("종자",) if kind == "samples" else RECIPES
        for recipe in recipes:
            for split in (False, True):
                for scale in (S600, None):
                    settings = {"split": split}
                    if extra:
                        settings.update(extra)
                    key = "%s|%s|%s|분리 %s|축척 %s" % (kind, name, recipe, "켬" if split else "끔",
                                                     "있음" if scale is not None else "없음")
                    if kind == "mask":
                        def run(v=value, r=recipe, st=settings, s=scale):
                            return separate_objects(v, recipe=r, settings=st, mm_per_px=s)
                    elif kind == "rgb":
                        def run(v=value, r=recipe, st=settings, s=scale):
                            return analyze_image(v, auto=True, mm_per_px=s, recipe=r, settings=st)
                    else:
                        def run(v=value, r=recipe, st=settings, s=scale):
                            return analyze_image(v, samples=PADDY_SAMPLES, mm_per_px=s, recipe=r, settings=st)
                    yield key, run


def all_fingerprints(root, extra=None):
    return {key: fingerprint(run()) for key, run in cases(root, extra)}


def main(argv):
    if len(argv) != 2:
        sys.stderr.write("쓰는 법: python tests/unit/thin_scenes.py <저장소 뿌리> <나올 json>\n")
        return 2
    root = os.path.abspath(argv[0])
    sys.path.insert(0, root)
    import plantimg
    where = os.path.dirname(os.path.dirname(os.path.abspath(plantimg.__file__)))
    if os.path.normcase(where) != os.path.normcase(root):
        raise SystemExit("plantimg 를 %s 가 아니라 %s 에서 읽었습니다." % (root, where))
    import subprocess
    try:
        commit = subprocess.run(["git", "-C", root, "rev-parse", "--short", "HEAD"], capture_output=True,
                                text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        commit = None
    record = {
        "note": "합성 장면의 결과 지문(SHA-256). tests/unit/thin_scenes.py 로 만들었습니다. 실제 사진이 아닙니다.",
        "commit": commit,
        "plantimg_version": plantimg.__version__,
        "python": sys.version.split()[0],
        "numpy": np.__version__,
        "cases": all_fingerprints(root),
    }
    with open(argv[1], "w", encoding="utf-8") as f:
        json.dump(record, f, ensure_ascii=False, indent=1)
        f.write("\n")
    sys.stdout.write("%d 건을 %s 에 적었습니다.\n" % (len(record["cases"]), argv[1]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
