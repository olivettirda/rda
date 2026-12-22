"""Phase 9b 마무리 MC-6: 화면 인스펙터의 권고에 'QA 그림'이 남지 않습니다.

화면에는 QA 그림이 없습니다(QA 그림은 내보낸 결과 폴더에 있습니다). 검증 D-04·V2-9b-02 의 규칙(엔진 권고의
'QA 그림에서 …'를 화면에서 따라 할 수 있는 글로 바꿔 보냄)을 엔진 권고에 'QA 그림'이 남은 나머지 경고 넷으로
넓혔습니다: large_object, auto_threshold_disagree, background_midtone_category(근거 있음·없음 두 갈래),
edge_midtone_category('QA 그림' 문장이 든 두 갈래. 글에 범주 이름이 들어감).
이 넷은 엔진 권고가 사진마다 달라집니다(범주 이름, 표본색 방법의 첫 문장, 근거의 유무). 그래서 권고 전체를 고정 글로
바꾸지 않고 'QA 그림'이 든 문장만 화면 글로 바꿉니다(plantimg.app.session.screen_advice). 나머지 문장과 message·banner,
엔진의 보관본, 내보낸 파일(분석조건.json 의 경고는 code·message), QA 그림의 주의 줄(banner)은 그대로입니다.

기대값의 출처
- 화면 글: 이 시험 안에 적은 글(SCREEN_SENTENCES). 글이 가리키는 단추·보기는 plantimg/app/static/index.html 에서
  확인합니다([색 범주]·[윤곽]·[번호]·[Otsu]).
- 엔진 글: plantimg.pipeline 이 낸 글(바뀌지 않았는지 견줌).
- 장면: tests/unit/test_pipeline_scan_warnings.py·test_pipeline_backdrop_advice.py 의 합성 장면과 표본색, 
  tests/acceptance/synth.py 의 C01 색(사용자 사진이 아닙니다).
이 파일의 시험은 고치기 전 판(2b025ec)에서 실패합니다(작업 보고에 실행 출력).
2026-12-21 마무리 재수정(검증 VA-01·VA-02)에서 흐린 테두리와 배경 두 색 '주의'의 화면 문장을 다듬었습니다
('사진을 확대해', ''자세히'에 적힌 번호의 물체'). 그 확인은 tests/unit/test_phase9b_final_refix.py 에 있습니다.
"""

import ast
import json
import os
import re
import sys

import numpy as np
import pytest

from plantimg import pipeline
from plantimg.api import write_image
from plantimg.pipeline import analyze_image
from tests.acceptance import synth
from tests.unit.test_pipeline_warning_text import one_meaning_problems, sentences

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from p5_helpers import make_client, put_recipe  # noqa: E402
import test_pipeline_backdrop_advice as BA  # noqa: E402
import test_pipeline_scan_warnings as SW  # noqa: E402

# 엔진의 'QA 그림' 문장 → 화면 문장. '{name}' 은 엔진이 넣은 범주 이름(작은따옴표 포함)입니다.
SCREEN_SENTENCES = {
    "large_object": [("QA 그림에서 큰 물체의 윤곽을 확인해 주십시오.",
                      "사진에서 큰 물체의 윤곽선을 확인해 주십시오.")],
    "auto_threshold_disagree": [("QA 그림에서 놓친 물체가 없는지 확인해 주십시오.",
                                 "사진에서 윤곽선 밖에 남은 물체나 물체 일부가 없는지 확인해 주십시오.")],
    "background_midtone_category": [
        ("QA 그림에서 그 물체가 재야 할 물체인지 확인해 주십시오.",
         "'자세히'에 적힌 번호의 물체가 재야 할 물체인지 사진에서 확인해 주십시오."),
        ("두 배경 색이 맞닿은 사진이면 QA 그림에서 그 경계에 잡힌 물체가 없는지 확인해 주십시오.",
         "두 배경 색이 맞닿은 사진이면 그 경계를 따라 윤곽선이 그려진 물체가 없는지 확인해 주십시오."),
    ],
    "edge_midtone_category": [("QA 그림에서 테두리에 잡힌 {name} 픽셀을 확인해 주십시오.",
                               "[색 범주]를 켜고 사진을 확대해 물체 테두리가 {name} 범주 색으로 칠해졌는지 "
                               "확인해 주십시오.")],
}
# 앞 단계에서 권고 전체를 고정 글로 바꾼 경고(검증 D-04·V2-9b-02, session.SCREEN_ADVICE). 이 시험은 글을 다시 보지 않고
# 'QA 그림'이 없는지만 봅니다(글은 tests/unit/test_app_verify_fixes.py·test_phase9b_refix.py).
# Phase 10(2026-12-22, 뺄 물체 후보 알림 둘)에서 권고 전체를 바꾸는 code 둘(odd_shape_objects, short_pieces)과 그
# 함수 둘을 더했습니다(docs/DECISIONS.md 2026-12-22 Phase 10). 예전 값은 앞의 넷, 함수 여덟, 글 10개였습니다.
WHOLE_ADVICE_CODES = ("split_suspect", "thin_removed_objects", "thin_fragments", "edge_removed_largest",
                      "odd_shape_objects", "short_pieces")
# pipeline.py 에서 'QA 그림'이 든 글(문서 문자열 밖)을 가진 함수와 그 경고 code. 엔진에 새 'QA 그림' 권고가 생기면
# 아래 시험이 실패하여 화면 글을 함께 정하게 합니다.
QA_TEXT_FUNCTIONS = {
    "_split_suspect_warning": "split_suspect",
    "_thin_removed_warning": "thin_removed_objects",
    "_thin_fragments_warning": "thin_fragments",
    "_edge_removed_warning": "edge_removed_largest",
    "_midtone_advice": "edge_midtone_category",
    "_large_object_warning": "large_object",
    "_auto_disagree_warning": "auto_threshold_disagree",
    "_background_midtone_warning": "background_midtone_category",
    "_odd_shape_warning": "odd_shape_objects",
    "_short_piece_warning": "short_pieces",
}
NAME = r"('.*?')"


def expected_screen(code, engine_advice):
    """엔진 권고에서 'QA 그림' 문장만 이 시험의 화면 문장으로 바꾼 글(맞는 규칙이 하나도 없으면 AssertionError)."""
    out, hits = engine_advice, 0
    for engine, screen in SCREEN_SENTENCES[code]:
        pattern = NAME.join(re.escape(part) for part in engine.split("{name}"))
        out, n = re.subn(pattern, lambda m, s=screen: s.replace("{name}", m.group(1) if m.groups() else ""), out)
        hits += n
    assert hits == 1, (code, engine_advice)
    return out


def check_screen_text(code, engine_advice, screen_advice):
    """화면 권고의 약속: 'QA'가 없고, 문장 수가 같고, 'QA 그림'이 없던 엔진 문장은 글자 그대로이고, 글 약속(DESIGN 7장)."""
    assert "QA" not in screen_advice, (code, screen_advice)
    assert sentences(screen_advice) == sentences(engine_advice), (engine_advice, screen_advice)
    kept = [s for s in re.split(r"(?<=[.])\s+", engine_advice) if "QA 그림" not in s]
    for s in kept:
        assert s in screen_advice, (s, screen_advice)
    assert one_meaning_problems(screen_advice) == [], screen_advice
    assert "!" not in screen_advice and "\uff01" not in screen_advice
    screen_advice.encode("cp949")


# ---------------------------------------------------------------------------
# 엔진이 내는 갈래마다 화면 글(엔진을 직접 부름)
# ---------------------------------------------------------------------------

TWO_KINDS_PAPER = {"배경": SW.BLACK, "종이": (120, 120, 120), "낟알": (220, 200, 140)}


@pytest.fixture(scope="module")
def engine_cases():
    """(이름, code, 엔진 권고) 목록. 장면은 이 파일 머리의 출처에 적은 합성 장면입니다."""
    runs = {
        "큰 물체·자동 임계값": analyze_image(SW.paper_scene(), auto=True, mm_per_px=0.1, recipe="종자"),
        "큰 물체·표본색": analyze_image(SW.paper_scene(), samples=TWO_KINDS_PAPER, mm_per_px=0.1, recipe="종자"),
        "Triangle": analyze_image(SW.triangle_loss_scene(), auto={"method": "triangle"}, mm_per_px=0.1,
                                  recipe="종자"),
        "두 배경·흐림": analyze_image(SW.paper_edge_scene(), samples=SW.TWO_BG, mm_per_px=0.1, recipe="종자"),
        "두 배경·선명": analyze_image(SW.paper_edge_scene(0), samples=SW.TWO_BG, mm_per_px=0.1, recipe="종자"),
    }
    out = []
    for name, r in runs.items():
        for w in r["warnings"]:
            if w["code"] in SCREEN_SENTENCES:
                out.append(("%s/%s/%s" % (name, w["code"], w["level"]), w["code"], w["advice"]))
    # 흐린 테두리 권고의 네 갈래(근거 0, 예를 들 수 없음, 예가 있음, 예 없이 배경만)를 같은 함수로 모두 부릅니다.
    failing = {"example": None, "candidates": [{"name": "파랑", "warning_categories": ["배유"]},
                                               {"name": "검정", "warning_categories": []}]}
    out.append(("흐린 테두리/근거 0", "edge_midtone_category",
                pipeline._midtone_advice("배", ["배유"], failing, has_evidence=False)))
    out.append(("흐린 테두리/예를 들 수 없음", "edge_midtone_category",
                pipeline._midtone_advice("배", ["배유"], failing)))
    out.append(("흐린 테두리/예가 있음", "edge_midtone_category",
                pipeline._midtone_advice("배", ["배유"], dict(failing, example="흰색"))))
    out.append(("흐린 테두리/예 없이 배경만", "edge_midtone_category",
                pipeline._midtone_advice("배", ["배유"], None)))
    out.append(("흐린 테두리/비게 되는 이름", "edge_midtone_category",
                pipeline._midtone_advice(" ", ["배유"], None, names=["배경", "배유", " "], has_evidence=False)))
    return out


def test_장면에서_네_경고와_두_갈래가_모두_나온다(engine_cases):
    got = {name.split("/", 1)[1] for name, _, _ in engine_cases if name.count("/") == 2}
    assert {"large_object/warning", "auto_threshold_disagree/warning", "background_midtone_category/warning",
            "background_midtone_category/info", "edge_midtone_category/warning",
            "edge_midtone_category/info"} <= got, got
    qa = [name for name, _, advice in engine_cases if "QA 그림" in advice]
    assert len(qa) >= 9, qa


def test_엔진의_QA_그림_문장만_화면_글로_바뀌고_나머지는_엔진_글_그대로다(engine_cases):
    from plantimg.app import session as SS
    for name, code, advice in engine_cases:
        screen = SS.screen_advice(code, advice)
        if "QA 그림" in advice:
            assert screen == expected_screen(code, advice), (name, screen)
            assert advice.count("QA 그림") == 1
        else:
            assert screen == advice, (name, screen)          # 'QA 그림'이 없는 갈래는 그대로
        check_screen_text(code, advice, screen)


def test_범주_이름은_엔진이_적은_그대로_화면_글에_들어간다():
    from plantimg.app import session as SS
    for b, names, shown in (("백색부", None, "'백색부'"), (" ", ["배경", "배유", " "], "'범주 3'"),
                            ("심복백(흰)", None, "'심복백(흰)'")):
        advice = pipeline._midtone_advice(b, ["배유"], None, names=names, has_evidence=False)
        assert "QA 그림에서 테두리에 잡힌 %s 픽셀을" % shown in advice
        screen = SS.screen_advice("edge_midtone_category", advice)
        assert screen.startswith("테두리가 흐린 사진이면 [색 범주]를 켜고 사진을 확대해 물체 테두리가 %s 범주 색으로 "
                                 "칠해졌는지 확인해 주십시오. " % shown), screen
        assert "두껍게 낀 %s 층은 이 판정의 근거로 세지 않습니다." % shown in screen


def test_권고가_없거나_다른_code_이면_건드리지_않는다():
    from plantimg.app import session as SS
    for code in ("no_scale", "many_small_objects", "holes_absorbed", "모르는 code"):
        assert SS.screen_advice(code, "QA 그림에서 확인해 주십시오.") == "QA 그림에서 확인해 주십시오."
    assert SS.screen_advice("large_object", None) is None
    assert SS.screen_advice("large_object", "") == ""
    # 권고 전체를 바꾸는 code 는 예전 판(2b025ec)처럼 엔진 권고가 무엇이든 SCREEN_ADVICE 의 글입니다.
    for code, text in SS.SCREEN_ADVICE.items():
        assert SS.screen_advice(code, None) == text
        assert SS.screen_advice(code, "다른 글") == text


def _qa_constants():
    """pipeline.py 의 글자 상수(문서 문자열 밖) 가운데 'QA 그림'이 든 것: [(함수 이름, 줄, 글)]."""
    path = os.path.join(ROOT, "plantimg", "pipeline.py")
    with open(path, encoding="utf-8") as f:
        tree = ast.parse(f.read())
    docs = set()
    for node in ast.walk(tree):
        body = getattr(node, "body", None)
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.ClassDef)) and body and isinstance(body[0], ast.Expr) \
                and isinstance(body[0].value, ast.Constant) and isinstance(body[0].value.value, str):
            docs.add(id(body[0].value))
    out = []
    for fn in [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]:
        for node in ast.walk(fn):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and "QA 그림" in node.value \
                    and id(node) not in docs:
                out.append((fn.name, node.lineno, node.value))
    return out


def test_엔진에서_QA_그림이_든_권고는_모두_화면_글_규칙이_있다():
    from plantimg.app import session as SS
    found = _qa_constants()
    assert {fn for fn, _, _ in found} == set(QA_TEXT_FUNCTIONS), found
    assert len(found) == 12, found
    for fn, line, text in found:
        code = QA_TEXT_FUNCTIONS[fn]
        filled = text.replace("%s", "'배'")
        screen = SS.screen_advice(code, filled)
        assert "QA 그림" not in screen, (fn, line, screen)
    assert set(SCREEN_SENTENCES) | set(WHOLE_ADVICE_CODES) == set(QA_TEXT_FUNCTIONS.values())
    assert set(WHOLE_ADVICE_CODES) == set(SS.SCREEN_ADVICE)


def test_화면_글이_가리키는_단추는_화면에_있다():
    with open(os.path.join(ROOT, "plantimg", "app", "static", "index.html"), encoding="utf-8") as f:
        html = f.read()
    # [색 범주]: 사진 보기 도구 줄의 겹쳐 보기 단추(표본색 결과에서만 보임). 범례 설명은 '분석한 물체 안만 칠함'.
    assert re.search(r'<button[^>]*id="show-categories-button"[^>]*>색 범주</button>', html)
    assert "분석한 물체 안만 칠합니다" in html
    # 윤곽선·번호: [윤곽]·[번호]는 처음부터 켜져 있습니다.
    assert re.search(r'id="show-outlines-button" aria-pressed="true">윤곽</button>', html)
    assert re.search(r'id="show-numbers-button" aria-pressed="true">번호</button>', html)
    # [Otsu]: 엔진 권고의 'Otsu로 바꿔 분석해 보십시오.'(그대로 둠)가 가리키는 임계값 방법 단추.
    assert re.search(r'data-value="otsu"[^>]*>Otsu</button>', html)
    for code, rules in SCREEN_SENTENCES.items():
        for _, screen in rules:
            for name in re.findall(r"\[([^\]]+)\]", screen):
                assert ">%s</button>" % name in html, (code, name)


# ---------------------------------------------------------------------------
# 화면 서버(분석 결과 API)와 엔진 글을 보는 다른 길
# ---------------------------------------------------------------------------

def _write_recipe(folder, name, samples):
    """표본색이 다 찬 '내 레시피' 파일(엔진 레시피 '종자'). samples: {범주: 색 또는 [색, ...]}."""
    cats = []
    for cname, cols in samples.items():
        cols = cols if isinstance(cols, list) else [cols]
        cats.append({"name": cname, "background": cname == "배경",
                     "points": [{"rgb": [int(v) for v in c], "x": 0, "y": 0, "image": "합성"} for c in cols]})
    data = {"format": "plantimg.recipe/1", "name": name, "engine_recipe": "종자", "definition": "Feret",
            "segmentation": {"kind": "samples"}, "categories": cats, "with_color": True, "settings": {}}
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, name + ".json"), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)


C01 = dict(synth.C01_COLORS)
BLUISH = {"배경": (4, 23, 194), "배유": (38, 131, 230), "배": (15, 58, 206)}
# (파일 이름, 영상, 레시피(None 이면 종자 형태), 분석 요청 본문, 나와야 할 (code, level))
API_SCENES = (
    ("큰 종이.png", lambda: SW.paper_scene(1050, 1400), None, {}, {("large_object", "warning")}),
    ("흰 띠.png", SW.triangle_loss_scene, None, {"method": "triangle"}, {("auto_threshold_disagree", "warning")}),
    ("종이 경계.png", SW.paper_edge_scene, "user:두 배경", {},
     {("edge_midtone_category", "warning"), ("background_midtone_category", "warning")}),
    ("종이 경계 선명.png", lambda: SW.paper_edge_scene(0), "user:두 배경", {},
     {("edge_midtone_category", "info"), ("background_midtone_category", "info")}),
    ("남색 흐림.png", lambda: BA.blurred_scene(C01["배경"], C01["배유"]), "user:남색", {},
     {("edge_midtone_category", "info")}),
    ("파랑 흐림.png", lambda: BA.blurred_scene(BLUISH["배경"], BLUISH["배유"]), "user:파랑 계열", {},
     {("edge_midtone_category", "warning")}),
)


@pytest.fixture(scope="module")
def analyzed(tmp_path_factory):
    """화면 서버로 장면을 열고 분석한 손님과 {파일 이름: 사진 번호}."""
    tmp = tmp_path_factory.mktemp("화면 권고 (MC-6)")
    api = make_client(tmp)
    mine = api.session.my_recipes_dir
    _write_recipe(mine, "두 배경", SW.TWO_BG)
    _write_recipe(mine, "남색", C01)
    _write_recipe(mine, "파랑 계열", BLUISH)
    api.session.close()
    api = make_client(tmp, name="결과 (화면)")                 # 새 세션이 '내 레시피'를 읽음
    folder = os.path.join(str(tmp), "사진 (합성)")
    os.makedirs(folder)
    ids = {}
    for name, make, recipe, body, _ in API_SCENES:
        path = os.path.join(folder, name)
        write_image(path, np.ascontiguousarray(make()))
        (pid,) = api.open(path)
        r = put_recipe(api, recipe or "seed_shape")
        assert r.status_code == 200, r.get_json()
        api.load(pid)
        api.analyze(pid, **body)
        ids[name] = pid
    yield api, ids
    api.session.close()


def _archive_warnings(api, pid):
    img = api.session.images[pid]
    return img.archives[img.analysis]["result"]["warnings"]


def test_화면_서버의_권고에는_QA_그림이_없고_엔진_보관본과_message_banner_는_그대로다(analyzed):
    api, ids = analyzed
    seen = set()
    for name, _, _, _, wanted in API_SCENES:
        pid = ids[name]
        before = json.dumps(_archive_warnings(api, pid), ensure_ascii=False, sort_keys=True)
        screen = api.result(pid)["warnings"]
        engine = {w["code"]: w for w in _archive_warnings(api, pid)}
        for w in screen:
            assert "QA 그림" not in (w.get("advice") or ""), (name, w["code"], w["advice"])
            if w["code"] not in SCREEN_SENTENCES:
                continue
            e = engine[w["code"]]
            seen.add((w["code"], w["level"]))
            assert "QA 그림" in e["advice"], (name, e["advice"])
            assert w["advice"] == expected_screen(w["code"], e["advice"]), (name, w["advice"])
            check_screen_text(w["code"], e["advice"], w["advice"])
            assert (w["message"], w["banner"], w["level"], w["details"]) == (e["message"], e["banner"], e["level"],
                                                                              e["details"])
        assert wanted <= {(w["code"], w["level"]) for w in screen}, (name, [(w["code"], w["level"]) for w in screen])
        # 화면으로 보낸 사본만 바꾸고 보관본(내보내기·QA 그림이 쓰는 엔진 결과)은 그대로입니다.
        assert json.dumps(_archive_warnings(api, pid), ensure_ascii=False, sort_keys=True) == before
    assert seen == {w for *_, wanted in API_SCENES for w in wanted}


def test_내보낸_분석_조건의_경고와_QA_주의_줄은_엔진_글_그대로다(analyzed):
    from plantimg import export as EX
    api, ids = analyzed
    pid = ids["종이 경계.png"]
    out = api.done(api.post("/api/export", {"image_ids": [pid]}))
    with open(os.path.join(out["folder"], "분석조건.json"), encoding="utf-8") as f:
        record = json.load(f)
    (image,) = record["images"]
    img = api.session.images[pid]
    res = img.archives[img.analysis]["result"]
    assert image["warnings"] == res["conditions"]["warnings"]
    assert image["warnings"] == [{"code": w["code"], "message": w["message"]} for w in res["warnings"]]
    assert {"edge_midtone_category", "background_midtone_category"} <= {w["code"] for w in image["warnings"]}
    # QA 그림 주의 줄은 보관본(엔진 결과)의 banner 입니다(권고 글은 들어가지 않음).
    banners = [w["banner"] for w in res["warnings"] if w["banner"]]
    assert EX._banner_lines(res) == list(dict.fromkeys(banners))
    assert not any("주십시오" in line for line in EX._banner_lines(res))
    assert os.path.isfile(os.path.join(out["folder"], image["qa_file"]))
