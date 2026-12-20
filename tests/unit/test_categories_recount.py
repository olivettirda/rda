"""범주 지도 다시 세기의 결정성과 내보내기 확인 갈래(DESIGN_P5 2.4.1·4.6, 시험 계획 6.2 ②) [C-11]."""

import copy
import os
import sys

import numpy as np
import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from p5_helpers import (analyze_samples, color_entry, load_synth, make_scenes,  # noqa: E402
                        samples_from_points)

from plantimg.api import read_image  # noqa: E402
from plantimg.export import ExportError, export_results  # noqa: E402
from plantimg.segment import classify_by_samples  # noqa: E402

LEAF_ORDER = ["배경", "건전", "황화", "괴사"]
SEED_ORDER = ["배경", "투명부", "백색부"]


@pytest.fixture(scope="module")
def scenes(tmp_path_factory):
    return make_scenes(tmp_path_factory.mktemp("장면 (재세기)"))


def cases(scenes):
    out = []
    for key, order, recipe in (("leaf", LEAF_ORDER, "잎"), ("seed", SEED_ORDER, "종자")):
        for which in ("path", "clean_path"):
            rgb = read_image(scenes[key][which])
            samples = samples_from_points(rgb, scenes[key]["points"], order, os.path.basename(scenes[key][which]))
            out.append(("%s/%s" % (key, which), rgb, samples, recipe))
    synth = load_synth()
    sc = synth.scene_c02_degraded()
    samples = [{"name": n, "background": n == "배경", "points": [{"rgb": list(c), "x": 0, "y": 0, "image": "c02"}]}
               for n, c in synth.C02_COLORS.items()]
    out.append(("C02 열화", sc["rgb"], samples, "잎"))
    return out


def test_다시_센_범주_지도는_분석_때와_같다(scenes):
    for name, rgb, samples, recipe in cases(scenes):
        res = analyze_samples(rgb, samples, recipe)
        want = res["category_labels"]
        eng = {c["name"]: [tuple(p["rgb"]) for p in c["points"]] for c in samples}
        names = [c["name"] for c in samples]
        assert res["category_names"] == names, name
        for kw in ({}, {"workers": 1, "chunk_rows": 37}):
            got, got_names = classify_by_samples(rgb, eng, **kw)
            assert got_names == names and np.array_equal(got, want), (name, kw)
        copy_rgb = np.array(rgb, copy=True)
        got, _ = classify_by_samples(copy_rgb, copy.deepcopy(eng))
        assert np.array_equal(got, want) and np.array_equal(copy_rgb, rgb), name


def leaf_export_parts(scenes):
    path = scenes["leaf"]["path"]
    rgb = read_image(path)
    samples = samples_from_points(rgb, scenes["leaf"]["points"], LEAF_ORDER, os.path.basename(path))
    res = analyze_samples(rgb, samples, "잎")
    return path, res, samples


def _files(root):
    out = []
    for dirpath, _dirs, files in os.walk(root):
        out += [os.path.join(dirpath, f) for f in files]
    return out


def test_고친_결과는_내보내지_않고_파일이_남지_않는다(scenes, tmp_path):
    path, res, samples = leaf_export_parts(scenes)
    # 고치지 않은 항목은 내보내짐
    ok = export_results([color_entry(path, res, samples)], str(tmp_path / "되는 결과"))
    assert os.path.isfile(os.path.join(ok["folder"], "분석조건.json"))
    lab = sorted(res["ratios"])[0]

    def broken(change):
        r = copy.deepcopy({k: v for k, v in res.items() if k != "category_labels"})
        r["labels"] = res["labels"]
        change(r)
        return r

    variants = {
        "counts+1": lambda r: r["ratios"][lab]["counts"].__setitem__("황화", r["ratios"][lab]["counts"]["황화"] + 1),
        "excluded+1": lambda r: r["ratios"][lab].__setitem__("excluded_px", r["ratios"][lab]["excluded_px"] + 1),
    }
    for name, change in variants.items():
        out_root = tmp_path / ("결과 " + name)
        out_root.mkdir()
        (out_root / "예전 결과.txt").write_text("그대로", encoding="utf-8")
        with pytest.raises(ExportError) as e:
            export_results([color_entry(path, broken(change), samples)], str(out_root))
        assert e.value.code == "category_mismatch", name
        assert e.value.message == ("'%s' 사진의 색 범주를 다시 셌더니 분석 때와 달라 내보내지 않았습니다."
                                   % os.path.basename(path))
        assert e.value.advice == "이 사진을 다시 분석한 뒤 내보내 주십시오."
        assert os.listdir(str(out_root)) == ["예전 결과.txt"], name
    # 범주 이름이 다르면(분석 결과 이름 목록과 다시 센 이름) 같은 오류
    out_root = tmp_path / "결과 이름"
    entry = color_entry(path, res, samples)
    entry["category_names"] = ["배경", "건전", "괴사", "황화"]
    with pytest.raises(ExportError) as e:
        export_results([entry], str(out_root))
    assert e.value.code == "category_mismatch"
    assert _files(str(out_root)) == []
