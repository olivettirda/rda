"""표시로 고르기(Phase 10 P10-4)와 사진 위 표시 글자(P10-3) 흐름 시험: 실제 서버와 실제 브라우저로 봅니다.

본 것
    - 종자 레시피로 물체가 10개 이상인 사진을 분석하면 개체 표 위 [빼기][되살리기] 옆에 단추 둘('△ 모양 다름 n',
      '싸 싸라기 의심 n')이 보입니다. n 은 그 표시가 붙고 아직 빼지 않은 물체 수입니다. 단추를 누르면 그 물체만 고르고
      (지금 고른 것을 바꿈) 빼지는 않습니다. [빼기] 뒤 n 이 줄고 0 이면 꺼지며, Ctrl+Z 로 돌아옵니다.
    - 키보드: Tab 으로 단추 둘과 [빼기]에 차례로 닿고 Enter 로 누릅니다. 이름(aria-label)은 '모양 다름 n개 고르기'처럼 읽히고
      기호는 화면 읽기에서 숨깁니다. 단추 묶음은 role=group, 이름 '표시로 고르기'입니다.
    - 내보내는 동안에는 [빼기]처럼 잠기고, 끝나면 풀립니다.
    - 표의 '주의' 칸은 '△ 모양 다름', '싸 싸라기 의심'처럼 글자와 뜻을 적습니다.
    - 사진 위 번호 알약: '△'·'싸' 가 번호 뒤에 붙고, 알약 폭은 글자 폭을 모두 담습니다(잘리지 않음. 3배 확대와 맞춤
      배율). 맞춤 배율에서 글자까지 넣은 알약이 짧은 조각보다 넓어도, 번호만이면 들어가는 물체는 번호가 숨지 않습니다.
      윤곽 모양은 바뀌지 않습니다(점선은 분리·테두리 물체만, 이 장면에는 없음. 픽셀로는 읽지 않고 그림으로 남김).
    - 창 폭 1520 px 이상에서는 단추에 이름이 보이고, 그보다 좁으면(1519·1440·1240·1100 px) 기호와 개수만 보입니다.
      표 도구 줄의 줄 수는 단추 묶음을 숨겼을 때(예전 화면)와 같고, 잘린 글자가 없고, 틸블루로 채운 버튼은 주 버튼
      하나입니다.
    - 물체 9개 사진(표시를 세지 않음)에서는 두 단추가 0 으로 꺼져 있고, 잎 레시피 결과에서는 묶음이 숨습니다.
    - 재수정(2026-12-22, docs/DECISIONS.md 2026-12-22 Phase 10 재수정 표):
      · V2-V2-01: 1366·1280·1050·1000 px 창에서도 표 도구 줄의 줄 수가 예전 화면(묶음 없음)과 같습니다(한 줄). 그 폭들에서는
        정의 머리글이 '정의'만 보이고 화면 읽기 이름은 '길이·폭 정의' 그대로입니다.
      · V2-V2-02: 두 표시가 다 붙은 물체가 있는 사진에서 [싸]의 설명(title)은 번호 옆 글자가 '싸'가 아닌 물체 수를 적고, 누르면
        그 물체도 고릅니다. 알림 글(banner·message)은 실제로 그려지는 글자를 적습니다.
      · V2-V2-03: 물체가 많은 사진을 맞춤 배율에서 모두 고르면(화면에 든 고른 물체가 30개 넘음) 고른 물체의 번호 알약도
        물체 안에 들 때만 그립니다(고르지 않았을 때와 같은 수). 3배로 확대해 화면의 고른 물체가 적으면 모두 그립니다.
    - 재수정 2차(2026-12-22, docs/DECISIONS.md 2026-12-22 Phase 10 재수정 2차 표):
      · R-01: '주의·알림' 칸의 뺄 물체 후보 알림은 뺀 물체를 빼고 다시 셉니다. 모양 다름 물체 둘을 [빼기]로 모두 빼면 그
        알림은 '모양이 다른 물체 2개(번호 …)를 모두 뺐습니다.'(라벨 '알림', 권고는 [되살리기])가 되어 꺼진 [△] 단추를
        가리키지 않습니다. Ctrl+Z 로 돌아오고, Ctrl+Y 로 다시 바뀌고, 표에서 골라 [되살리기]하면 돌아옵니다. 하나만 빼면
        남은 하나로 센 글('모양이 다른 물체 1개는 …(번호 옆 △)')과 예전 권고입니다. 짧은 물체 알림은 그대로입니다.

    - 재수정 3차(2026-12-22, docs/DECISIONS.md 2026-12-22 Phase 10 재수정 3차 표):
      · R2-01: 표시가 일곱씩 붙은 사진에서 [△ 7]→[빼기] 하면 알림이 '모양이 다른 물체 7개(번호 …)를 모두 뺐습니다.'가 되고
        번호 일곱을 모두 적습니다('외 n개'로 줄이지 않음). [싸 7]→[빼기]도 같습니다.

하는 일
    1) tests/unit/object_mark_scenes.py 의 합성 장면 다섯(낟알 모양 14개 + 'ㄴ' 자 + 큰 물체 + 짧은 조각 + 먼지, 낟알 7개 +
       'ㄴ' 자 + 짧은 조각, 두 표시가 다 붙는 작은 'ㄴ' 자가 든 장면, 물체 68개 장면, 'ㄴ' 자 7 + 짧은 조각 7 장면)을 PNG 로
       쓰고 600 dpi 해상도 청크를 넣습니다(실제 사진이 아닙니다).
    2) 화면 서버를 띄웁니다(이 시험이 띄운 것만 PID 로 멈춤).
    3) node 로 tools/phase10_mark_e2e.js 를 돌려 본 것을 JSON 으로 받습니다. 기대값은 이 파일에서 서버 결과의 표시
       (rows[].flags)와 그린 장면(물체가 든 칸)으로 따로 셈합니다.
node·Playwright 가 없으면 건너뜁니다. PLANTIMG_REQUIRE_BROWSER=1 이면 건너뛰지 않고 실패합니다.
보고 JSON 과 그림(PNG)을 남기려면 PLANTIMG_E2E_KEEP 에 폴더를 주십시오.
"""

import importlib.util
import json
import os
import subprocess

import pytest

from plantimg.api import write_image
from plantimg.app import session as SS
from plantimg.qa import mark_for_flags
from tests.integration.test_app_e2e import _no_browser, _node_env
from tests.integration.test_app_parts_e2e import PartsServer
from tests.unit import object_mark_scenes as S

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
E2E_JS = os.path.join(ROOT, "tools", "phase10_mark_e2e.js")
NODE_TIMEOUT = 480

FIRST = "표시 장면 (1).png"
SECOND = "물체 아홉 (2).png"
BOTH = "두 표시 장면 (3).png"
MANY = "낟알 많음 (4).png"
SEVEN = "표시 일곱 (5).png"
ZOOM = 3

ODD, SHORT = "odd_shape", "short_piece"
NAMES = {ODD: "모양 다름", SHORT: "싸라기 의심"}
GLYPHS = {ODD: "△", SHORT: "싸"}


def _tool(name):
    spec = importlib.util.spec_from_file_location("plantimg_p10s2_" + name, os.path.join(ROOT, "tools", name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    node, env = _node_env()
    if node is None:
        _no_browser(env)
    base = str(tmp_path_factory.mktemp("표시로 고르기 (합성)"))
    keep = os.environ.get("PLANTIMG_E2E_KEEP")
    out_dir = os.path.abspath(keep) if keep else os.path.join(base, "보고")
    os.makedirs(out_dir, exist_ok=True)
    folder = os.path.join(base, "낟알 [표시] 사진")
    os.makedirs(folder)
    scenes = _tool("phase7_scenes")
    for name, rgb in ((FIRST, S.scene(S.MAIN_KINDS)), (SECOND, S.scene(S.NINE_KINDS)), (BOTH, S.both_scene()),
                      (MANY, S.scene(S.MANY_KINDS, cols=S.MANY_COLS)), (SEVEN, S.scene(S.SEVEN_KINDS))):
        path = os.path.join(folder, name)
        write_image(path, rgb)
        scenes.add_png_dpi(path, 600)
    results = os.path.join(base, "결과")
    my_recipes = os.path.join(base, "내 레시피")
    regions = os.path.join(base, "영역 (시험)", "영역")
    os.makedirs(my_recipes)
    server = PartsServer(results, my_recipes, regions)
    try:
        config = {"url": server.url, "folder": folder, "first": FIRST, "second": SECOND, "both": BOTH, "many": MANY,
                  "seven": SEVEN, "zoom": ZOOM,
                  "shots": os.path.join(out_dir, "그림") if keep else None}
        config_path = os.path.join(out_dir, "mark_config.json")
        report_path = os.path.join(out_dir, "mark_report.json")
        with open(config_path, "w", encoding="utf-8") as f:
            json.dump(config, f, ensure_ascii=False, indent=1)
        if os.path.exists(report_path):
            os.remove(report_path)
        done = subprocess.run([node, E2E_JS, "--config", config_path, "--report", report_path], cwd=ROOT, env=env,
                              capture_output=True, timeout=NODE_TIMEOUT)
        assert os.path.isfile(report_path), "보고 파일이 없습니다: %s" % done.stderr.decode("utf-8", "replace")
        with open(report_path, encoding="utf-8") as f:
            report = json.load(f)
    finally:
        server.stop()
    return {"report": report, "steps": report["steps"], "node_exit": done.returncode,
            "node_stderr": done.stderr.decode("utf-8", "replace")}


def step(run, name):
    if name not in run["steps"]:
        pytest.fail("흐름이 '%s' 걸음까지 가지 못했습니다. 멈춘 곳: %s\n%s"
                    % (name, run["report"]["error"], run["node_stderr"]))
    return run["steps"][name]


# ---------------------------------------------------------------------------
# 기대값: 서버 결과의 표시(rows[].flags)와 그린 장면(물체의 경계 상자 가운데가 든 칸)으로 따로 셈합니다
# ---------------------------------------------------------------------------

def rows_of(run):
    return step(run, "analyzed")["result"]["rows"]


def kind_of(row, kinds):
    x, y, w, h = row["bbox"]
    col = int((x + w / 2.0 - S.MARGIN) // S.CELL_W)
    line = int((y + h / 2.0 - S.MARGIN) // S.CELL_H)
    return kinds[line * 5 + col]


def flagged(run, flag):
    return sorted(r["label"] for r in rows_of(run) if flag in r["flags"])


def pick_text(flag, n, wide):
    return "%s %s %d" % (GLYPHS[flag], NAMES[flag], n) if wide else "%s %d" % (GLYPHS[flag], n)


def pick_title(flag, n, other=0):
    """단추 설명. other 는 고를 물체 가운데 다른 표시가 먼저라 번호 옆 글자가 그 기호가 아닌 물체 수(재수정 V2-V2-02)."""
    meaning = {ODD: "낟알이 아닐 수 있음", SHORT: "길이가 짧음"}[flag]
    if not n:
        return "번호 옆에 %s가 붙은 물체 가운데 빼지 않은 것이 없습니다." % GLYPHS[flag]
    if other:
        return ("%s 표시가 붙은 물체(%s) 가운데 아직 빼지 않은 %d개를 고릅니다. 그 가운데 %d개는 다른 표시가 먼저라 번호 옆 "
                "글자가 %s가 아닙니다. 빼려면 고른 뒤 [빼기]를 누르십시오." % (NAMES[flag], meaning, n, other, GLYPHS[flag]))
    return ("번호 옆에 %s가 붙은 물체(%s) 가운데 아직 빼지 않은 %d개를 고릅니다. 빼려면 고른 뒤 [빼기]를 누르십시오."
            % (GLYPHS[flag], meaning, n))


def picked_text(flag, n):
    return "%s 표시가 붙은 물체 %d개를 골랐습니다. 빼려면 [빼기]를 누르십시오." % (NAMES[flag], n)


def check_button(s, flag, n, enabled, wide=False, other=0):
    """단추 하나: 보이고, 글·이름·설명·잠금이 n 에 맞고, 기호는 화면 읽기에서 숨김."""
    b = s["odd" if flag == ODD else "short"]
    assert b["shown"] and b["flag"] == flag
    assert b["text"] == pick_text(flag, n, wide), b["text"]
    assert b["name"] == "%s %d개 고르기" % (NAMES[flag], n)
    assert b["title"] == pick_title(flag, n, other)
    assert b["glyph"] == {"text": GLYPHS[flag], "shown": True, "hidden": "true"}
    assert b["count"]["text"] == str(n) and b["count"]["shown"]
    assert b["label"]["text"] == NAMES[flag] and b["label"]["shown"] is wide
    assert b["disabled"] is (not enabled)
    assert not b["primary"], "틸블루로 채우지 않습니다(주 버튼만 채움)"
    assert b["scroll"][0] <= b["scroll"][1], "단추 글이 잘리지 않습니다"


def test_흐름이_끝까지_돈다(run):
    assert run["report"]["error"] is None, run["report"]["error"]
    assert run["node_exit"] == 0, run["node_stderr"]
    watch = run["report"]["watch"]
    assert watch["external"] == [] and watch["unexpected"] == [], watch


def test_장면의_물체에_엔진_표시가_붙는다(run):
    """그린 장면: 'ㄴ' 자와 큰 물체는 모양 다름, 짧은 조각은 싸라기 의심, 낟알과 먼지에는 표시가 없습니다.
    화면 서버의 글자(rows[].mark)는 QA 그림과 같은 함수의 값입니다."""
    rows = rows_of(run)
    assert len(rows) == len(S.MAIN_KINDS) == 18
    want = {"grain": [], "L": [ODD], "big": [ODD], "short": [SHORT], "dust": []}
    by_kind = {}
    for r in rows:
        kind = kind_of(r, S.MAIN_KINDS)
        by_kind.setdefault(kind, []).append(r["label"])
        assert [f for f in r["flags"] if f in (ODD, SHORT)] == want[kind], (r, kind)
        assert r["mark"] == mark_for_flags(r["flags"])
    assert {k: len(v) for k, v in by_kind.items()} == {"grain": 14, "L": 1, "big": 1, "short": 1, "dust": 1}
    assert len(flagged(run, ODD)) == 2 and len(flagged(run, SHORT)) == 1
    s = step(run, "analyzed")
    assert s["result"]["sg_measured"] is True and s["result"]["recipe"] == "seed_shape"
    codes = [w["code"] for w in s["result"]["warnings"]]
    assert codes[-2:] == ["odd_shape_objects", "short_pieces"]


def test_분석하기_전에는_묶음이_없고_분석하면_단추_둘이_개수와_함께_보인다(run):
    assert step(run, "opened")["group"]["shown"] is False
    s = step(run, "analyzed")
    assert s["group"] == {"shown": True, "role": "group", "name": "표시로 고르기"}
    check_button(s, ODD, 2, True)
    check_button(s, SHORT, 1, True)
    assert s["selection"] == [] and s["tableCount"] == "물체 18개"


def test_표의_주의_칸은_글자와_뜻을_적는다(run):
    s = step(run, "analyzed")
    notes = dict((label, text) for label, text in s["notes"])
    for r in rows_of(run):
        if ODD in r["flags"]:
            assert notes[r["label"]] == "△ 모양 다름"
        elif SHORT in r["flags"]:
            assert notes[r["label"]] == "싸 싸라기 의심"
        else:
            assert notes[r["label"]] == "", r


def test_사진_위_알약에_글자가_붙고_잘리지_않는다(run):
    """윤곽을 끄고 3배로 확대해 번호 자리의 알약을 읽습니다. 알약 폭은 같은 글꼴로 잰 '번호 + 사이 2 px + 글자 + 좌우
    5 px'(올림)와 1 px 안에서 같고, 높이는 16 px, 뒤 글자 자리에 흰 글자 픽셀이 있습니다. 표시가 없는 물체의 알약은 번호만."""
    pills = step(run, "pills")
    labels = step(run, "pillLabels")
    marked = flagged(run, ODD) + flagged(run, SHORT)
    assert sorted(set(labels) & set(marked)) == sorted(marked) and len(labels) == len(marked) + 2
    marks = {r["label"]: r["mark"] for r in rows_of(run)}
    for p in pills:
        assert p["fonts"] is True and p["zoom"] == ZOOM
        assert p["mark"] == marks[p["label"]]
        assert abs(p["measuredWidth"] - p["expectedWidth"]) <= 1, p
        assert p["measuredHeight"] == 16, p
        if p["mark"]:
            assert p["mark"] in ("△", "싸")
            assert p["glyphWidth"] > 9 and p["glyphBright"] >= 10, p
            assert p["expectedWidth"] >= p["numberWidth"] + 2 + p["glyphWidth"] + 10, p
            assert p["numberBright"] >= 10, "번호도 보입니다: %s" % p
        else:
            assert p["glyphWidth"] == 0 and p["expectedWidth"] == int(-(-(p["numberWidth"] + 10) // 1)), p


def test_맞춤_배율에서도_글자가_번호를_숨기지_않는다(run):
    """처음 보이는 맞춤 배율(고른 물체 없음, 마우스는 사진 밖)에서 짧은 조각의 '번호 + 싸' 알약은 물체의 긴 변보다 넓지만
    보입니다. 번호만이면 들어가는 물체는 글자를 붙여도 번호가 숨지 않습니다(viewer.js fitWidth). 'ㄴ' 자는 팔이 가늘어
    번호만으로도 숨는 물체(예전 규칙 그대로)라 숨습니다."""
    assert step(run, "fitSelection") == []
    fit = {p["label"]: p for p in step(run, "fitPills")}
    by_kind = {kind_of(r, S.MAIN_KINDS): r["label"] for r in rows_of(run) if r["flags"]}
    short = fit[by_kind["short"]]
    assert short["zoom"] < 1
    assert short["expectedWidth"] > max(short["box"]) >= short["bareWidth"], short   # 글자까지는 넓고 번호만은 들어감
    assert short["measuredWidth"] == short["expectedWidth"] and short["glyphBright"] >= 10, short
    big = fit[by_kind["big"]]
    assert big["measuredWidth"] == big["expectedWidth"], big
    assert fit[by_kind["L"]]["measuredWidth"] == 0, "가는 'ㄴ' 자는 번호만으로도 들어가지 않아 예전처럼 숨습니다"


def test_단추를_누르면_그_표시의_물체만_고르고_빼지_않는다(run):
    before = step(run, "before")
    assert len(before["selection"]) == 1 and before["selection"][0] not in flagged(run, ODD)
    s = step(run, "pickOdd")
    odd = flagged(run, ODD)
    assert s["selection"] == odd and s["ariaSelected"] == odd, "지금 고른 것을 바꿉니다(더하지 않음)"
    assert s["excludedRows"] == [] and s["version"] == before["version"], "고르기만 하고 빼지 않습니다"
    assert s["tableCount"] == "물체 18개 · 고른 물체 2개"
    assert s["live"] == picked_text(ODD, 2)
    assert s["focus"] == "pick-odd-button" and s["excludeEnabled"] and not s["includeEnabled"]
    check_button(s, ODD, 2, True)


def test_빼기_뒤에는_개수가_줄어_0_이면_꺼지고_되돌리면_돌아온다(run):
    odd = flagged(run, ODD)
    s = step(run, "excludedOdd")
    assert sorted(r["label"] for r in s["result"]["rows"] if r["user_excluded"]) == odd
    assert s["excludedRows"] == odd
    check_button(s, ODD, 0, False)
    check_button(s, SHORT, 1, True)
    u = step(run, "undoOdd")
    assert not any(r["user_excluded"] for r in u["result"]["rows"]) and u["excludedRows"] == []
    check_button(u, ODD, 2, True)
    # 하나만 빼면 하나 줄고, 누르면 남은 것만 고릅니다
    one = step(run, "oneOdd")
    assert one in odd
    e = step(run, "excludedOne")
    assert e["excludedRows"] == [one]
    check_button(e, ODD, 1, True)
    rest = step(run, "pickOddRest")
    assert rest["selection"] == [x for x in odd if x != one]
    assert rest["live"] == picked_text(ODD, 1)
    check_button(step(run, "undoOne"), ODD, 2, True)


ALL_GONE_ADVICE = "되살리려면 개체 표에서 그 물체를 골라 [되살리기]를 누르십시오."


def mark_notices(run, name):
    return step(run, name)["markNotices"]


def test_빼면_주의_알림_칸의_글이_바뀌고_되돌리면_돌아온다(run):
    """재수정 2차 R-01: 빼기 → 알림 바뀜 → 되돌리기 → 돌아옴, 다시 하기 → 바뀜, 새로 고침 → 그대로, 되살리기 → 돌아옴.
    하나만 빼면 다시 셈."""
    odd = flagged(run, ODD)
    by = {w["code"]: w for w in step(run, "analyzed")["result"]["warnings"]}
    first = mark_notices(run, "analyzed")
    assert first["odd_shape_objects"] == {"kind": "주의", "text": by["odd_shape_objects"]["banner"],
                                          "advice": SS.SCREEN_ADVICE["odd_shape_objects"],
                                          "more": by["odd_shape_objects"]["message"]}
    assert first["odd_shape_objects"]["advice"].startswith("개체 표 위 [△] 단추를 누르면 ")
    gone = {"kind": "알림", "text": "모양이 다른 물체 2개(번호 %s)를 모두 뺐습니다." % ", ".join(map(str, odd)),
            "advice": ALL_GONE_ADVICE, "more": None}
    e = step(run, "excludedOdd")
    assert e["markNotices"]["odd_shape_objects"] == gone, "꺼진 [△] 단추를 가리키지 않습니다"
    assert e["markNotices"]["short_pieces"] == first["short_pieces"]
    check_button(e, ODD, 0, False)
    assert mark_notices(run, "undoOdd") == first
    r = step(run, "redoOdd")
    assert r["markNotices"]["odd_shape_objects"] == gone and r["markNotices"]["short_pieces"] == first["short_pieces"]
    assert r["excludedRows"] == odd
    check_button(r, ODD, 0, False)
    # 화면을 새로 고쳐 다시 열어도 같습니다(서버가 /result 를 지금 뺀 물체로 셈)
    f = step(run, "reloadedOdd")
    assert f["markNotices"] == r["markNotices"] and f["excludedRows"] == odd
    check_button(f, ODD, 0, False)
    p = step(run, "pickedExcluded")
    assert p["selection"] == odd and p["includeEnabled"] and not p["excludeEnabled"]
    i = step(run, "includeOdd")
    assert i["excludedRows"] == [] and i["markNotices"] == first
    check_button(i, ODD, 2, True)
    # 하나만 빼면 남은 하나로 다시 셉니다(권고는 그대로: 단추가 1 로 켜져 있음)
    one = step(run, "oneOdd")
    left = [x for x in odd if x != one]
    partial = mark_notices(run, "excludedOne")["odd_shape_objects"]
    assert partial["kind"] == "주의" and partial["advice"] == first["odd_shape_objects"]["advice"]
    assert partial["text"] == "모양이 다른 물체 1개는 낟알이 아닐 수 있습니다(번호 옆 △)"
    assert partial["more"].startswith("번호 옆 '△' 물체 1개(번호 %d)는 " % left[0])
    assert mark_notices(run, "undoOne") == first


def test_표시_물체가_여섯_개_넘어도_모두_빼면_알림은_번호를_모두_적는다(run):
    """재수정 3차 R2-01: 'ㄴ' 자 7 + 짧은 조각 7 장면. [△ 7]→[빼기] 뒤 모양 다름 알림은 일곱 번호를 모두 적은
    '모두 뺐음'(라벨 '알림', 권고는 [되살리기])이고 짧은 물체 알림은 그대로입니다. 이어 [싸 7]→[빼기] 뒤 짧은 물체 알림도
    일곱 번호를 모두 적습니다. 어느 글에도 '외 n개'가 없습니다."""
    s = step(run, "seven")
    rows = s["result"]["rows"]
    odd = sorted(r["label"] for r in rows if ODD in r["flags"])
    short = sorted(r["label"] for r in rows if SHORT in r["flags"])
    assert len(rows) == 28 and len(odd) == 7 and len(short) == 7 and not set(odd) & set(short)
    check_button(s, ODD, 7, True)
    check_button(s, SHORT, 7, True)
    first = s["markNotices"]
    e = step(run, "sevenOdd")
    assert e["picked"] == odd and e["excludedRows"] == odd
    assert e["markNotices"]["odd_shape_objects"] == {
        "kind": "알림", "text": "모양이 다른 물체 7개(번호 %s)를 모두 뺐습니다." % ", ".join(map(str, odd)),
        "advice": ALL_GONE_ADVICE, "more": None}
    assert e["markNotices"]["short_pieces"] == first["short_pieces"]
    check_button(e, ODD, 0, False)
    f = step(run, "sevenShort")
    assert f["picked"] == short and f["excludedRows"] == sorted(odd + short)
    assert f["markNotices"]["short_pieces"] == {
        "kind": "알림", "text": "짧은 물체 7개(번호 %s)를 모두 뺐습니다." % ", ".join(map(str, short)),
        "advice": ALL_GONE_ADVICE, "more": None}
    assert f["markNotices"]["odd_shape_objects"] == e["markNotices"]["odd_shape_objects"]
    for notice in list(e["markNotices"].values()) + list(f["markNotices"].values()):
        assert " 외 " not in (notice["text"] or "") + (notice["more"] or ""), notice
    check_button(f, SHORT, 0, False)


def test_키보드로_단추_둘과_빼기에_차례로_닿는다(run):
    short = flagged(run, SHORT)
    s = step(run, "keyPickShort")
    assert s["focusAfterTab"] == "pick-short-button"
    assert s["selection"] == short and s["live"] == picked_text(SHORT, 1) and s["focus"] == "pick-short-button"
    e = step(run, "keyExcludeShort")
    assert e["focusBeforeExclude"] == "exclude-button", "단추 다음 Tab 은 [빼기]입니다(개수 글은 건너뜀)"
    assert sorted(r["label"] for r in e["result"]["rows"] if r["user_excluded"]) == short
    check_button(e, SHORT, 0, False)
    check_button(e, ODD, 2, True)
    assert e["focus"] == "object-table", "[빼기]가 잠기면 초점은 표로 갑니다(예전 규칙)"
    u = step(run, "undoShort")
    check_button(u, SHORT, 1, True)


def test_내보내는_동안에는_빼기처럼_잠긴다(run):
    d = step(run, "exportDuring")
    assert "export" in d["busy"]
    assert d["odd"]["disabled"] and d["short"]["disabled"] and not d["excludeEnabled"]
    a = step(run, "exportAfter")
    assert "export" not in a["busy"]
    check_button(a, ODD, 2, True)
    check_button(a, SHORT, 1, True)
    assert a["excludeEnabled"]


@pytest.mark.parametrize("name, wide, rows", [("w1520", True, 1), ("w1519", False, 1), ("w1440", False, 1),
                                              ("w1240", False, 2), ("w1100", False, 2),
                                              # 재수정 V2-V2-01: 예전에는 이 폭들에서 묶음 때문에 두 줄이 되었습니다
                                              ("w1366", False, 1), ("w1280", False, 1), ("w1050", False, 1),
                                              ("w1000", False, 1)])
def test_창_폭마다_표_도구_줄의_줄_수는_예전과_같고_잘린_글자가_없다(run, name, wide, rows):
    """1520 px 이상에서는 이름까지, 그보다 좁으면 기호와 개수만 보입니다. 단추 묶음을 숨겼을 때(예전 화면)와 줄 수가
    같습니다. 잘린 글자·꺾인 단추가 없고, 틸블루로 채운 버튼은 주 버튼 하나입니다(designAudit).
    1520 px 보다 좁으면 정의 머리글은 '정의'만 보이고 화면 읽기 이름(글 전체)은 '길이·폭 정의'입니다(재수정 V2-V2-01)."""
    s = step(run, name)
    check_button(s, ODD, 2, True, wide=wide)
    check_button(s, SHORT, 1, True, wide=wide)
    assert s["tools"]["rows"] == s["tools"]["rowsWithout"] == rows, s["tools"]
    head = s["tools"]["head"]
    assert head["full"] == "길이·폭 정의" and head["text"] == ("길이·폭 정의" if wide else "정의"), head
    assert head["scroll"][0] <= head["scroll"][1], head
    assert s["tools"]["scroll"][0] <= s["tools"]["scroll"][1]
    audit = s["audit"]
    assert audit["problems"] == [], audit["problems"]
    assert audit["clipped"] == [] and audit["wrapped"] == []
    assert audit["filledButtons"] == ["export-button"], audit["filledButtons"]


def test_두_표시가_다_붙은_물체는_단추_설명과_알림_글이_실제_글자를_적는다(run):
    """재수정 V2-V2-02: [싸]는 짧은 조각(번호 옆 '싸')과 작은 'ㄴ' 자(두 표시, 번호 옆 '△')를 함께 세고 고릅니다. 설명은
    그 가운데 하나는 번호 옆 글자가 '싸'가 아니라고 적고, 알림 글은 글자별로 번호를 묶습니다."""
    s = step(run, "both")
    rows = s["result"]["rows"]
    both = [r["label"] for r in rows if ODD in r["flags"] and SHORT in r["flags"]]
    only = [r["label"] for r in rows if SHORT in r["flags"] and ODD not in r["flags"]]
    assert len(both) == 1 and len(only) == 1
    marks = {r["label"]: r["mark"] for r in rows}
    assert marks[both[0]] == "△" and marks[only[0]] == "싸"
    check_button(s, SHORT, 2, True, other=1)
    check_button(s, ODD, 1, True)
    by = {w["code"]: w for w in s["result"]["warnings"]}
    assert by["short_pieces"]["banner"] == "짧은 물체 2개는 싸라기일 수 있습니다(번호 옆 싸·△)"
    assert by["short_pieces"]["message"].startswith(
        "번호 옆 '싸' 물체 1개(번호 %d)와 '△' 물체 1개(번호 %d)는 " % (only[0], both[0]))
    assert by["odd_shape_objects"]["banner"] == "모양이 다른 물체 1개는 낟알이 아닐 수 있습니다(번호 옆 △)"
    p = step(run, "bothPickShort")
    assert p["selection"] == sorted(only + both) and p["live"] == picked_text(SHORT, 2)


def test_많이_고르면_고른_물체의_번호도_물체_안에_들_때만_그린다(run):
    """재수정 V2-V2-03: 물체 68개 장면, 맞춤 배율(번호 알약이 물체보다 커서 숨는 크기). 모두 고른 뒤(화면에 든 고른 물체
    68개) 그린 번호 알약 수는 고르지 않았을 때와 같습니다(예전에는 68개를 모두 맨 위에 그려 사진을 덮었음). 마우스를 올린
    물체의 알약은 그래도 그립니다. [싸]로 다섯만 고르면(30개 이하) 예전처럼 다섯 모두 그립니다."""
    m = step(run, "many")
    none, all_, hovered, few = m["none"], m["all"], m["hovered"], m["few"]
    assert none["rows"] == len(S.MANY_KINDS) == 68 and none["selected"] == 0 and none["zoom"] < 1
    assert none["labelsDrawn"] < none["rows"], "맞춤 배율에서 숨는 알약이 있는 장면이어야 합니다: %s" % none
    assert all_["selected"] == all_["inView"] == 68 and all_["zoom"] == none["zoom"]
    assert all_["selectedLabelsFit"] is True and all_["labelsDrawn"] == none["labelsDrawn"], (none, all_)
    assert hovered["selected"] == 68 and hovered["labelsDrawn"] == none["labelsDrawn"] + 1, (none, hovered)
    assert few["selected"] == few["inView"] == 5 and few["zoom"] == none["zoom"], few
    assert few["selectedLabelsFit"] is False and few["labelsDrawn"] == none["labelsDrawn"] + 5, (none, few)


def test_표시를_세지_않은_사진에서는_0_으로_꺼지고_잎_레시피에서는_숨는다(run):
    nine = step(run, "nine")
    assert nine["rows"] == len(S.NINE_KINDS) == 9 and nine["result"]["sg_measured"] is True
    assert not any(f in (ODD, SHORT) for r in nine["result"]["rows"] for f in r["flags"])
    assert nine["group"]["shown"]
    check_button(nine, ODD, 0, False)
    check_button(nine, SHORT, 0, False)
    leaf = step(run, "leaf")
    assert leaf["photoRecipe"] == "leaf_shape" and leaf["result"]["recipe"] == "leaf_shape"
    assert leaf["result"]["sg_measured"] is False and leaf["status"] == "analyzed"
    assert leaf["group"]["shown"] is False
    assert leaf["odd"]["disabled"] and leaf["short"]["disabled"]
