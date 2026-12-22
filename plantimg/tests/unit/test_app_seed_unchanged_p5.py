"""종자 형태만 쓰는 흐름은 Phase 5 뒤에도 그대로(DESIGN_P5 2.5·4.1·6.4, 시험 계획 6.2 ⑦).

응답 키 집합은 test_app_sg_api 의 BASE 집합(바탕 커밋에서 정한 값)을 그대로 씁니다. 엔진 부르기와 내보내기 항목은
1bf70fc 의 session.py 가 넘기던 키와 견줍니다(바탕 트리에서 읽어 아래에 글자 그대로 적음).
"""

import pytest

from plantimg.app import engine
from plantimg.recipes import load_recipe

from . import test_app_sg_api as SG

BASE_SETTINGS_KEYS = {"method", "value", "given", "resolved"}            # 1bf70fc _settings_view
NEW_INFO_SETTINGS_KEYS = {"recipe", "recipe_name", "recipe_kind", "recipe_pending"}
NEW_RESULT_SETTINGS_KEYS = {"recipe", "recipe_name", "recipe_kind"}
BASE_ANALYZE_KWARGS = {"auto", "mm_per_px", "recipe", "settings"}         # 1bf70fc _analysis_steps
BASE_EXPORT_ENTRY_KEYS = {"path", "sha256", "name", "folder", "size_bytes", "user_excluded", "scale", "read_notes",
                          "analyzed_at", "result", "labels_loader", "labels_shape"}   # + 'rgb'(지금 보는 사진)
BASE_EXPORT_KWARGS = {"recipe_name", "definition", "app_info", "progress", "recipe"}
COLOR_ENTRY_KEYS = {"category_columns", "color_columns", "category_samples", "category_names", "category_colors",
                    "category_background", "samples", "recipe_name", "recipe_id"}


@pytest.fixture
def recorded(monkeypatch):
    seen = {"analyze": [], "export": []}
    real_analyze, real_export = engine.analyze_image, engine.export_results

    def analyze(rgb, **kw):
        seen["analyze"].append(kw)
        return real_analyze(rgb, **kw)

    def export(images, out_root, **kw):
        seen["export"].append({"images": images, "kw": kw})
        return real_export(images, out_root, **kw)

    monkeypatch.setattr(engine, "analyze_image", analyze)
    monkeypatch.setattr(engine, "export_results", export)
    return seen


@pytest.mark.parametrize("mine", [None, "내 레시피"])
def test_종자_형태_흐름의_응답_키와_엔진_부르기(tmp_path, SG_scene, recorded, mine):
    from .p5_helpers import make_client
    client = SG.make_client(tmp_path) if mine is None else make_client(tmp_path, my_recipes_dir=mine)
    try:
        st = client.get("/api/state").get_json()
        assert set(st["recipe"]) == SG.BASE_RECIPE_KEYS | {"sg", "thin_limits"}
        assert st["recipe_id"] == "seed_shape"
        (pid,) = client.open(SG_scene["path"])
        info = client.info(pid)
        assert set(info) == SG.BASE_INFO_KEYS | {"thin"}
        assert set(info["settings"]) == BASE_SETTINGS_KEYS | NEW_INFO_SETTINGS_KEYS
        assert info["settings"]["recipe"] == "seed_shape" and info["settings"]["recipe_kind"] == "auto_threshold"
        assert info["settings"]["recipe_pending"] is None
        client.load(pid)
        client.analyze(pid, settings={"split": True})
        res = client.result(pid)
        assert set(res) == SG.BASE_RESULT_KEYS | {"sg_measured", "thin"}
        assert set(res["settings"]) == BASE_SETTINGS_KEYS | NEW_RESULT_SETTINGS_KEYS
        assert set(res["summary"]) == SG.BASE_SUMMARY_KEYS
        for row in res["rows"]:
            assert set(row) == SG.BASE_ROW_KEYS | {"sg_lines"}       # sg_lines 는 SG 단계부터(test_app_sg_api 와 같음)
        for col in res["columns"]:
            extra = set(col) - set(SG.BASE_COLUMN_KEYS)
            assert extra <= {"source", "replaces"} and col.get("source") in (None, "sg")
        assert [c["key"] for c in res["columns"]][-6:] == SG.SG_KEYS
        # 엔진 부르기: 1bf70fc 와 같은 키(with_color·samples·background 를 넘기지 않음)
        (kw,) = recorded["analyze"]
        assert set(kw) == BASE_ANALYZE_KWARGS
        assert kw["recipe"] == "종자" and kw["settings"] == {"split": True}
        # 편집·되돌리기 응답
        # (Phase 10 재수정 2차: 뺄 물체 후보 알림이 있는 결과의 답에는 'mark_warnings' 가 붙음. SG.edit_keys 설명)
        body = client.edit(pid, "exclude", [1]).get_json()
        assert set(body) == SG.edit_keys(res) and set(body["changed"]) <= {"scale", "analysis", "exclusions"}
        body = client.undo(pid).get_json()
        assert set(body) == SG.edit_keys(res) and set(body["changed"]) <= {"scale", "analysis", "exclusions"}
        # 내보내기 항목·인자
        r = client.post("/api/export", {})
        assert set(r.get_json()) == SG.BASE_EXPORT_RESP_KEYS | {"definition"}
        out = client.done(r)
        assert set(out) == SG.BASE_EXPORT_KEYS | {"definition", "qa_lines"}
        (call,) = recorded["export"]
        (entry,) = call["images"]
        assert set(entry) - {"rgb"} == BASE_EXPORT_ENTRY_KEYS
        assert not (set(entry) & COLOR_ENTRY_KEYS)
        assert set(call["kw"]) == BASE_EXPORT_KWARGS
        assert call["kw"]["recipe_name"] == "종자 형태" and call["kw"]["recipe"] == load_recipe("seed_shape")
        assert call["kw"]["definition"] == "Feret"
        state = client.get("/api/state").get_json()
        assert "recipes" not in state["last_export"]
    finally:
        client.session.close()


@pytest.fixture(scope="module")
def SG_scene(tmp_path_factory):
    """test_app_sg_api 의 장면(정조 선)을 같은 함수로 만듭니다."""
    import os
    from plantimg.api import write_image
    tool = SG.load_tool()
    base = str(tmp_path_factory.mktemp("종자 형태 그대로"))
    path = os.path.join(base, "정조 선.png")
    write_image(path, SG.E.T.to_rgb(SG.E.paddy_with_line()))
    tool._add_png_dpi(path, 600)
    return {"path": path}
