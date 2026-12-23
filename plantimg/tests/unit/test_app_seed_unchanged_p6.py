"""종자 형태만 쓰는 흐름은 부분 영역 레시피를 켠 세션(Session(part_recipes=True, regions_dir=…))에서도 그대로입니다
(DESIGN_P6 5.9 끝, 7.7).

test_app_seed_unchanged_p5 의 시험 함수(응답 키·엔진 부르기·내보내기 항목 단언)를 고치지 않고, 그 시험이 손님을 만드는
두 함수(test_app_sg_api.make_client, p5_helpers.make_client)만 부분 영역을 켠 세션으로 바꿔 한 번 더 부릅니다.
"""

import os

import pytest

from plantimg.app.server import create_app
from plantimg.app.session import Session

from . import p5_helpers
from . import test_app_seed_unchanged_p5 as P5
from . import test_app_sg_api as SG
from .test_app_api import COOKIE, PORT, TOKEN, Api

recorded = P5.recorded
SG_scene = P5.SG_scene


def _part_client(tmp_path, recipe=None, my_recipes_dir=None, name="결과"):
    mine = os.path.join(str(tmp_path), my_recipes_dir) if my_recipes_dir is not None else None
    session = Session(recipe=recipe, results_dir=os.path.join(str(tmp_path), name),
                      app_info={"program": "plantimg", "version": "시험"}, memory_probe=lambda: None,
                      my_recipes_dir=mine, part_recipes=True, regions_dir=os.path.join(str(tmp_path), "영역"))
    app = create_app(token=TOKEN, cookie=COOKIE, port=PORT, session=session, reveal=None, dialog_runner=None,
                     dialog_platform="linux", run_id="시험")
    return Api(app)


@pytest.mark.parametrize("mine", [None, "내 레시피"])
def test_부분_영역을_켠_세션에서도_종자_형태_흐름은_그대로(tmp_path, SG_scene, recorded, mine, monkeypatch):
    made = []

    def sg_client(tmp, recipe=None, name="결과"):
        made.append("sg")
        return _part_client(tmp, recipe=recipe, name=name)

    def p5_client(tmp, recipe=None, my_recipes_dir="내 레시피", name="결과", jobs=None):
        assert jobs is None
        made.append("p5")
        return _part_client(tmp, recipe=recipe, my_recipes_dir=my_recipes_dir, name=name)

    monkeypatch.setattr(SG, "make_client", sg_client)
    monkeypatch.setattr(p5_helpers, "make_client", p5_client)
    P5.test_종자_형태_흐름의_응답_키와_엔진_부르기(tmp_path, SG_scene, recorded, mine)
    assert made == (["sg"] if mine is None else ["p5"])
    # 영역 폴더를 만들지 않았습니다(부분 영역 레시피 사진이 없음)
    assert not os.path.exists(os.path.join(str(tmp_path), "영역"))


def test_부분_영역을_켠_세션의_상태(tmp_path):
    api = _part_client(tmp_path)
    try:
        st = api.get("/api/state").get_json()
        assert [r["id"] for r in st["recipes"]] == ["seed_shape", "seed_color", "leaf_shape", "leaf_lesion",
                                                     "seed_shape_samples", "embryo_area",
                                                     "stem_section"]          # Phase 11(P11-C): 기본 다섯째
        assert st["regions_dir"] == os.path.join(str(tmp_path), "영역")
        assert set(st["recipe"]) == SG.BASE_RECIPE_KEYS | {"sg", "thin_limits"}
    finally:
        api.session.close()
