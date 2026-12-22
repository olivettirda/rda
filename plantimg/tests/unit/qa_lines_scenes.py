"""QA 그림 계측 선 시험(tests/unit/test_qa_measure_lines.py)이 함께 쓰는 장면과 QA 그림 지문(SHA-256).

모두 합성 장면입니다(실제 사진이 아닙니다). pytest 가 모으는 시험 파일이 아니라 도움 모듈입니다.

지문(qa_fingerprint)
    draw_qa 가 돌려준 배열(JPEG 으로 묶기 전)을 줄인 것입니다.
    - 'full'  : 배열 전체의 SHA-256.
    - 'geom'  : 사진 부분(위쪽 H 행)에서 알약 사각형(info['pills'])을 0 으로 지운 배열의 SHA-256. 윤곽·점선·지시선·
                범주 지도처럼 글자가 아닌 표시만 견줍니다. 사진 아래 여백(안내 글)은 넣지 않습니다.
    - 'pills' : 알약 자리 목록(글, (x, y, w, h, 글자 크기), 종류) 그대로.
    - 'text'  : 그림에 글자가 있는가(알약이나 안내 줄). 없으면 'full' 로 견줄 수 있습니다.
    글자는 Pillow(FreeType)가 그립니다. 다른 PC 의 Pillow 가 글자 픽셀을 조금 다르게 그릴 수 있어, 글자가 있는 그림은
    'geom' 과 'pills' 로, 글자가 없는 그림은 'full' 로도 견줍니다.

바탕 지문 만들기(한 번만. 결과는 tests/unit/data/qa_lines_base.json 에 고정합니다)
    <파이썬> tests/unit/qa_lines_scenes.py <plantimg 가 든 저장소 뿌리> <나올 json>
    저장소 뿌리를 sys.path 맨 앞에 넣고 그 plantimg 로 그립니다. 2026-12-10 에 바탕 커밋 2471a78(SG 3단계, QA 그림에
    계측 선이 생기기 전)을 git worktree 로 따로 꺼내 이 명령으로 만들었습니다.
"""

import hashlib
import importlib.util
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))


def _load_thin_scenes():
    spec = importlib.util.spec_from_file_location("qa_lines_thin_scenes", os.path.join(HERE, "thin_scenes.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


T = _load_thin_scenes()
S600 = T.S600

# 범주 장면의 낟알 표본색(합성 장면을 칠한 낟알 색과 같음)
GRAIN_SAMPLE = T.PADDY_SAMPLES["낟알"]


# ---------------------------------------------------------------------------
# 장면
# ---------------------------------------------------------------------------

def _disk(shape, cx, cy, r):
    yy, xx = np.mgrid[0:shape[0], 0:shape[1]]
    return (xx + 0.5 - cx) ** 2 + (yy + 0.5 - cy) ** 2 <= r * r


def grey_scene(shape=(600, 800), value=128):
    """회색 사진에 보통 물체, 주의 물체(분리·테두리), 분리 의심, 뺀 물체 둘(tests/unit/test_qa_design.py 의 busy_scene)."""
    from plantimg import qa
    rgb = np.full(shape + (3,), value, dtype=np.uint8)
    labels = np.zeros(shape, dtype=np.int32)
    labels[_disk(shape, 300, 300, 40)] = 1
    labels[_disk(shape, 450, 300, 40)] = 2
    labels[_disk(shape, 600, 450, 40)] = 3
    labels[0:60, 700:760] = 4
    flags = {2: ["split"], 3: ["split", qa.SUSPECT_FLAG], 4: ["edge"]}
    excluded = [{"reason": "edge", "bbox": [0, 500, 50, 60]}, {"reason": "small", "bbox": [200, 480, 8, 8]}]
    banner = ["축척 없음: 길이·면적이 px 단위입니다", "분리 의심 1개(?)"]
    return rgb, labels, flags, excluded, banner


# Phase 10(2026-12-22)의 뺄 물체 후보 표시와 그 알림(docs/SPEC.md 5.6). 이 정조 장면은 '종자' 레시피 결과 물체가
# 10개 이상이라 표시('△' 하나, '싸' 넷)와 알림 둘이 붙습니다. 이 도움 모듈의 지문은 '계측 선을 주지 않으면 그림이 바탕 커밋
# 2471a78 과 같은가'를 보므로, 바탕 커밋에 없던 이 표시와 알림을 빼고(thin_scenes.without_phase10_result) draw_qa·내보내기에
# 주는 입력을 바탕과 같게 합니다(그림 함수의 동작은 그대로 견줍니다). 표시를 그리는 것은 tests/unit/test_qa_object_marks.py 가
# 봅니다.


def paddy(phase10_marks=False):
    """합성 정조 장면(thin_scenes.paddy_scene, 1200 × 1800, 600 dpi 로 봄)을 '종자' 레시피 기본값으로 분석합니다.
    phase10_marks 가 거짓(기본)이면 Phase 10 표시와 알림을 지웁니다(위 설명).
    돌려주는 값: (rgb, analyze_image 결과)."""
    from plantimg.pipeline import analyze_image
    mask, _ = T.paddy_scene()
    rgb = T.to_rgb(mask)
    res = analyze_image(rgb, auto=True, mm_per_px=S600, recipe="종자")
    if not phase10_marks:
        res = T.without_phase10_result(res)
    return rgb, res


def banner_of(res):
    out = []
    for w in res.get("warnings") or ():
        text = w.get("banner") if isinstance(w, dict) else None
        if isinstance(text, str) and text.strip() and text.strip() not in out:
            out.append(text.strip())
    return out or None


def draw_cases():
    """draw_qa 를 부를 사례 {이름: (rgb, labels, 인자 dict)}. 바탕 커밋에도 있는 인자만 씁니다."""
    cases = {}
    rgb, labels, flags, excluded, banner = grey_scene()
    for area in ("below", "overlay"):
        for numbers in (True, False):
            cases["회색|%s|번호 %s" % (area, "씀" if numbers else "안 씀")] = (
                rgb, labels, dict(numbers=numbers, flags=flags, excluded=excluded, banner=banner, notice_area=area))
    cases["회색|글자 없음"] = (rgb, labels, dict(numbers=False))
    prgb, res = paddy()
    plab = res["labels"]
    base = dict(flags=res["objects"], excluded=res["excluded"], banner=banner_of(res))
    cases["정조|기본"] = (prgb, plab, dict(base))
    cases["정조|선 굵기 4"] = (prgb, plab, dict(base, line_width=4))
    cat = (plab > 0).astype(np.int32)
    cases["정조|범주"] = (prgb, plab, dict(base, category_labels=cat, category_names=["배경", "낟알"],
                                         category_colors={"낟알": GRAIN_SAMPLE}))
    cases["정조|글자 없음"] = (prgb, plab, dict(numbers=False))
    return cases, (prgb, res)


# ---------------------------------------------------------------------------
# 지문
# ---------------------------------------------------------------------------

def _sha(arr):
    a = np.ascontiguousarray(arr)
    h = hashlib.sha256()
    h.update(repr((a.shape, str(a.dtype))).encode("utf-8"))
    h.update(a.tobytes())
    return h.hexdigest()


def qa_fingerprint(img, info, height):
    """draw_qa 가 돌려준 배열 img 와 그 info, 사진 높이 height 로 지문 dict 를 만듭니다."""
    photo = np.array(img[:height], copy=True)
    pills = []
    for text, rect, kind in info.get("pills", []):
        x, y, w, h = (int(v) for v in rect[:4])
        photo[max(0, y):max(0, y + h), max(0, x):max(0, x + w)] = 0
        pills.append([str(text), [int(v) for v in rect], str(kind)])
    return {
        "shape": [int(v) for v in img.shape],
        "full": _sha(img),
        "geom": _sha(photo),
        "pills": pills,
        "text": bool(pills) or bool(info.get("notice_rows")),
    }


def draw_with_info(draw_qa, rgb, labels, kwargs):
    info = {}
    img = draw_qa(rgb, labels, info=info, **kwargs)
    return img, info


def export_item(res, user_excluded):
    """export._prepare 에 넣을 사진 하나(원본 파일은 읽지 않으므로 경로·SHA-256 은 형식만 맞춤)."""
    return {"path": os.path.join(HERE, "정조 합성.png"), "sha256": "0" * 64, "result": res,
            "user_excluded": list(user_excluded), "scale": {"mm_per_px": S600, "method": "dpi"},
            "read_notes": [], "analyzed_at": "2026-12-10T09:00:00+09:00"}


EXPORT_CASES = {"내보내기|뺌 없음": [], "내보내기|2·5 뺌": [2, 5]}


def export_qa(export, res, rgb, user_excluded, definition=None):
    """export._qa_image 로 그린 QA 배열과 그때 draw_qa 의 info. definition 을 주면 it['definition'] 에 넣습니다
    (export_results 가 넣는 것과 같음). 바탕 커밋에서는 None 으로 부릅니다."""
    (it,) = export._prepare([export_item(res, user_excluded)])
    if definition is not None:
        it["definition"] = definition
    captured = {}
    real = export.draw_qa

    def wrapped(*args, **kwargs):
        kwargs["info"] = captured
        return real(*args, **kwargs)

    export.draw_qa = wrapped
    try:
        img = export._qa_image(it, rgb, np.array(res["labels"], copy=True))
    finally:
        export.draw_qa = real
    return img, captured


def all_fingerprints(root):
    if root:
        sys.path.insert(0, os.path.abspath(root))
    from plantimg import export
    from plantimg.qa import draw_qa
    cases, (prgb, res) = draw_cases()
    out = {}
    for name, (rgb, labels, kwargs) in cases.items():
        img, info = draw_with_info(draw_qa, rgb, labels, kwargs)
        out[name] = qa_fingerprint(img, info, rgb.shape[0])
    for name, user in EXPORT_CASES.items():
        img, info = export_qa(export, res, prgb, user)
        out[name] = qa_fingerprint(img, info, prgb.shape[0])
    return out


def main(argv):
    if len(argv) != 3:
        print("쓰는 법: python qa_lines_scenes.py <저장소 뿌리> <나올 json>")
        return 2
    root, out_path = argv[1], argv[2]
    prints = all_fingerprints(root)
    import plantimg
    record = {
        "note": "합성 장면의 QA 그림 지문(SHA-256). tests/unit/qa_lines_scenes.py 로 만들었습니다. 실제 사진이 아닙니다.",
        "plantimg_version": getattr(plantimg, "__version__", None),
        "python": sys.version.split()[0],
        "numpy": np.__version__,
        "cases": prints,
    }
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(record, f, ensure_ascii=False, indent=1, sort_keys=True)
    print("%d 사례를 %s 에 썼습니다." % (len(prints), out_path))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
