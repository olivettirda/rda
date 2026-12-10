"""사용자 결정 D5(2026-12-08): plantimg.api 에 analyze_image 를 여섯 번째 공개 함수로 더합니다.

SPEC 8장의 다섯 함수는 그대로입니다(같은 모듈의 같은 객체). 이 파일의 시험은 bd4d3b5 판에서는 실패합니다
(plantimg.api 에 analyze_image 가 없음).
"""

import inspect

import plantimg.api as api
from plantimg import io, measure, pipeline, segment, split

SPEC_FIVE = ["read_image", "write_image", "measure_objects", "split_touching", "classify_by_samples"]


def test_analyze_image_는_pipeline_의_같은_함수다():
    from plantimg.api import analyze_image
    assert analyze_image is pipeline.analyze_image


def test_공개_이름은_SPEC_8장의_다섯과_analyze_image_다():
    # 2026-12-10: 추가 명세(docs/SPEC_추가_SG방식_종자형태.md 7장)의 SG 함수 둘을 뒤에 더했습니다. 앞의 여섯은 그대로입니다.
    assert api.__all__ == SPEC_FIVE + ["analyze_image"] + ["measure_objects_sg", "remove_thin_parts"]
    for name in api.__all__:
        assert callable(getattr(api, name))


def test_SPEC_8장의_다섯_함수는_그대로다():
    assert api.read_image is io.read_image and api.write_image is io.write_image
    assert api.measure_objects is measure.measure_objects
    assert api.split_touching is split.split_touching
    assert api.classify_by_samples is segment.classify_by_samples
    assert list(inspect.signature(api.read_image).parameters) == ["path"]
    assert list(inspect.signature(api.write_image).parameters)[:2] == ["path", "rgb"]
    assert list(inspect.signature(api.measure_objects).parameters)[:2] == ["mask", "mm_per_px"]
    assert list(inspect.signature(api.split_touching).parameters) == ["mask"]
    assert list(inspect.signature(api.classify_by_samples).parameters)[:2] == ["rgb", "samples"]


def test_모듈_설명에_여섯_번째라는_결정이_적혀_있다():
    doc = api.__doc__
    assert "여섯 번째" in doc and "2026-12-08" in doc and "SPEC 8장" in doc


def test_SG_두_함수는_plantimg_sg_의_같은_함수이고_인자는_추가_명세_7장_그대로다():
    """2026-12-10: 추가 명세 7장의 measure_objects_sg, remove_thin_parts 를 더했습니다(앞의 여섯은 그대로)."""
    from plantimg import sg
    assert api.measure_objects_sg is sg.measure_objects_sg
    assert api.remove_thin_parts is sg.remove_thin_parts
    m = inspect.signature(api.measure_objects_sg).parameters
    assert list(m) == ["mask", "mm_per_px", "labels"]
    assert m["mm_per_px"].default is None and m["labels"].default is None
    r = inspect.signature(api.remove_thin_parts).parameters
    assert list(r) == ["mask", "iterations", "kernel"]
    assert r["iterations"].default == 0 and r["kernel"].default == "rect"     # 함수 인자 기본값은 7장 그대로
    assert "SG" in api.__doc__ and "2026-12-10" in api.__doc__
