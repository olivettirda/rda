"""plantimg/app/static/viewer.js 의 순수 함수(화면 없이 Node 로 돌릴 수 있는 것)를 서버 쪽 파이썬과 맞대어 봅니다.

보는 것
  (가) 윤곽 2진 꼴 PLO1: JS 의 decodeOutlines 가 plantimg.app.viewer.encode_outlines·decode_outlines 와 같은지.
  (나) 타일 단계 고르기와 좌표: 2^L 이 아니라 사진 정보의 scale_x·scale_y 를 쓰는지(홀수 크기를 올림한 단계).
  (다) 누른 자리의 물체: 겹치면 가장 작은 물체(구멍 안의 물체)를 고르는지.
  그 밖에 전역 이름이 PlantimgViewer 하나뿐인지, 단순화 윤곽이 약속한 거리 안에 있는지 봅니다.

기대값은 JS 를 옮겨 적어 만들지 않았습니다. 시험마다 어디에서 온 값인지 주석에 적었습니다
(서버의 파이썬 함수, 라벨 영상, 손으로 센 값, docs/PHASE4_PLAN.md 3장의 규칙).

node 가 없으면 node 를 쓰는 시험은 건너뜁니다. 환경 변수 PLANTIMG_REQUIRE_BROWSER=1 을 주면 건너뛰지 않고 실패합니다
(tests/integration/test_app_e2e.py 와 같은 규칙입니다. 화면 쪽 확인을 꼭 돌려야 하는 단계에서 씁니다).
화면에 붙는 부분(그리기, 누르기, 휠)은 브라우저가 있어야 해서 여기서 보지 않습니다.
"""

import base64
import json
import os
import shutil
import struct
import subprocess

import numpy as np
import pytest
from scipy import ndimage

from plantimg.app import viewer as V
from plantimg.measure import outline_polygons

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
VIEWER_JS = os.path.join(ROOT, "plantimg", "app", "static", "viewer.js")
NODE = shutil.which("node")
REQUIRE_BROWSER = "PLANTIMG_REQUIRE_BROWSER"
NO_NODE = "node 가 없어 viewer.js 를 돌릴 수 없습니다"


def _no_node():
    """node 가 없을 때: 보통은 건너뜁니다. PLANTIMG_REQUIRE_BROWSER=1 이면 건너뛰지 않고 실패합니다(검증 R1-07).
    이 파일만 따로 돌려도 '돌리지 못한 것'이 '통과'로 읽히지 않게 합니다."""
    if os.environ.get(REQUIRE_BROWSER) == "1":
        pytest.fail("%s. %s=1 이므로 건너뛰지 않습니다." % (NO_NODE, REQUIRE_BROWSER))
    pytest.skip(NO_NODE + ".")

# JS 본문 앞뒤에 붙는 글. 본문은 V(순수 함수), input(파이썬이 넘긴 값), bytes(b64)(ArrayBuffer 로 바꿈)를 쓰고 out 에 답을 담습니다.
_PRELUDE = r"""
'use strict';
const fs = require('fs');
const viewerPath = process.argv[2];
const V = require(viewerPath);
const input = JSON.parse(fs.readFileSync(process.argv[3], 'utf8'));
const bytes = (b64) => { const b = Buffer.from(b64, 'base64'); return b.buffer.slice(b.byteOffset, b.byteOffset + b.byteLength); };
let out = null;
"""
_POSTLUDE = r"""
fs.writeFileSync(process.argv[4], JSON.stringify(out));
"""


def run_js(tmp_path, body, payload=None):
    """JS 본문을 node 로 돌리고 out 을 돌려줍니다. 임시 파일은 pytest 의 tmp_path 에만 씁니다.
    node 가 없으면 건너뛰거나(_no_node) 실패합니다."""
    if NODE is None:
        _no_node()
    script = tmp_path / "run.js"
    src = tmp_path / "in.json"
    dst = tmp_path / "out.json"
    script.write_text(_PRELUDE + body + _POSTLUDE, encoding="utf-8")
    src.write_text(json.dumps(payload if payload is not None else {}), encoding="utf-8")
    proc = subprocess.run([NODE, str(script), VIEWER_JS, str(src), str(dst)], capture_output=True, timeout=180)
    assert proc.returncode == 0, proc.stderr.decode("utf-8", "replace")
    return json.loads(dst.read_text(encoding="utf-8"))


def b64(data):
    return base64.b64encode(bytes(data)).decode("ascii")


# ---------------------------------------------------------------------------
# 전역 이름과 내보내는 것
# ---------------------------------------------------------------------------

PURE_NAMES = ["decodeOutlines", "chooseLevel", "levelToImage", "tileRect", "visibleTiles", "fitZoom", "clampView",
              "imageToScreen", "screenToImage", "nextZoomStep", "pointInPolygon", "polygonArea", "distanceToPolygon",
              "simplifyOutline", "lodForZoom", "lodTolerance", "buildGrid", "prepareObjects", "hitTest",
              "nestingDepths", "labelFits"]


def test_require_gives_pure_functions_only(tmp_path):
    # 약속: Node 에서 require 하면 DOM 없이 쓰는 순수 함수만 줍니다. create 는 브라우저에서만 있습니다.
    got = run_js(tmp_path, r"""
out = {
  names: Object.keys(V).filter((k) => typeof V[k] === 'function').sort(),
  hasCreate: 'create' in V,
  globalAdded: typeof globalThis.PlantimgViewer,
  tile: V.TILE_SIZE, maxZoom: V.MAX_ZOOM, pixelZoom: V.PIXEL_ZOOM,
};
""")
    assert got["names"] == sorted(PURE_NAMES)
    assert got["hasCreate"] is False
    assert got["globalAdded"] == "undefined"
    # 타일 크기는 서버(plantimg.app.viewer.TILE_SIZE)와 같아야 합니다. 800 %·200 % 는 PHASE4_PLAN '사진 보기' 줄의 값입니다.
    assert got["tile"] == V.TILE_SIZE
    assert got["maxZoom"] == 8
    assert got["pixelZoom"] == 2


def test_browser_global_is_only_plantimg_viewer(tmp_path):
    # 약속: viewer.js 는 전역 이름을 PlantimgViewer 하나만 만듭니다.
    # 브라우저처럼 window 가 곧 전역인 빈 문맥에서 파일을 그대로 돌려, 전역에 생긴 이름을 셉니다(document 는 주지 않습니다).
    got = run_js(tmp_path, r"""
const vm = require('vm');
const sandbox = {};
sandbox.window = sandbox;
vm.createContext(sandbox);
const before = Object.getOwnPropertyNames(sandbox);
vm.runInContext(fs.readFileSync(viewerPath, 'utf8'), sandbox, { filename: 'viewer.js' });
const after = Object.getOwnPropertyNames(sandbox);
const api = sandbox.PlantimgViewer;
out = {
  added: after.filter((k) => before.indexOf(k) < 0),
  create: typeof api.create,
  decode: typeof api.decodeOutlines,
  functions: Object.keys(api).filter((k) => typeof api[k] === 'function').sort(),
};
""")
    assert got["added"] == ["PlantimgViewer"]
    assert got["create"] == "function"
    assert got["decode"] == "function"
    assert got["functions"] == sorted(PURE_NAMES + ["create"])


# ---------------------------------------------------------------------------
# (가) 윤곽 2진 꼴 PLO1
# ---------------------------------------------------------------------------

_DECODE_JS = r"""
const toList = (m) => Array.from(m, ([label, o]) => [label, Array.from(o.xs), Array.from(o.ys), o.xs.constructor.name]);
const buf = bytes(input.data);
const fromBuffer = toList(V.decodeOutlines(buf));
// Node 의 Buffer 처럼 큰 버퍼의 가운데를 가리키는 뷰(byteOffset 이 0 이 아님)로 주어도 같아야 합니다.
const padded = new Uint8Array(buf.byteLength + 3);
padded.set(new Uint8Array(buf), 3);
const fromView = toList(V.decodeOutlines(padded.subarray(3)));
out = { fromBuffer, fromView };
"""


def _random_polygons():
    rng = np.random.default_rng(20261209)
    polys = {}
    labels = [0, 1, 2, 65535, 65536, 2 ** 31, 2 ** 32 - 1]
    labels += [int(v) for v in rng.integers(3, 2 ** 32 - 1, size=30)]
    for label in labels:
        n = int(rng.integers(1, 300))
        steps = rng.integers(-40, 41, size=(n, 2))
        start = rng.integers(-5000, 20000, size=2)
        pts = start + np.cumsum(steps, axis=0)
        polys[label] = (pts[:, 0].astype(np.int64), pts[:, 1].astype(np.int64))
    # 16비트를 넘는 걸음(넓은 걸음)이 섞인 다각형
    xs = np.cumsum([-123456, 40000, 3, -100000, 5, 32767, -32767, 32768, -32768, 1, 70000])
    ys = np.cumsum([98765, -3, -50000, 7, 200000, -32767, 32767, 0, 0, -32768, 32768])
    polys[77] = (xs, ys)
    # i32 의 양 끝
    polys[78] = (np.array([-2 ** 31, 2 ** 31 - 1, 0, -2 ** 31]), np.array([2 ** 31 - 1, -2 ** 31, 5, -2 ** 31]))
    # 꼭짓점 하나
    polys[79] = (np.array([12]), np.array([-34]))
    return polys


def test_decode_matches_python_encoder_and_decoder(tmp_path):
    # 기대값의 출처: 서버가 실제로 보내는 바이트(plantimg.app.viewer.encode_outlines)와 그 짝인 decode_outlines.
    polys = _random_polygons()
    data = V.encode_outlines(polys)
    expected = V.decode_outlines(data)
    got = run_js(tmp_path, _DECODE_JS, {"data": b64(data)})
    for key in ("fromBuffer", "fromView"):
        rows = got[key]
        assert [r[0] for r in rows] == sorted(polys)          # 번호가 작은 것부터(encode_outlines 의 약속)
        for label, xs, ys, kind in rows:
            assert kind == "Int32Array"
            ex, ey = expected[label]
            assert xs == ex.tolist() and ys == ey.tolist(), "물체 %d 가 decode_outlines 와 다릅니다." % label
            ox, oy = polys[label]
            assert xs == [int(v) for v in ox] and ys == [int(v) for v in oy], "물체 %d 가 원래 좌표와 다릅니다." % label


def test_decode_hand_written_bytes(tmp_path):
    # 기대값의 출처: encode_outlines 머리말의 꼴 설명을 보고 손으로 적은 바이트(인코더를 거치지 않음).
    #   물체 7: 첫 꼭짓점 (10, 20), 보통 걸음 (+5, −3) → (15, 17), 넓은 걸음으로 (100000, −70000).
    #   물체 4000000000: 꼭짓점 하나 (−1, −2).
    data = b"PLO1" + struct.pack("<I", 2)
    data += struct.pack("<IIii", 7, 3, 10, 20) + struct.pack("<hh", 5, -3) + struct.pack("<hhii", -32768, 0, 100000, -70000)
    data += struct.pack("<IIii", 4000000000, 1, -1, -2)
    got = run_js(tmp_path, _DECODE_JS, {"data": b64(data)})
    assert [r[:3] for r in got["fromBuffer"]] == [[7, [10, 15, 100000], [20, 17, -70000]], [4000000000, [-1], [-2]]]
    # 물체가 없는 자료는 머리 8바이트뿐이고 빈 Map 입니다.
    empty = run_js(tmp_path, _DECODE_JS, {"data": b64(V.encode_outlines({}))})
    assert empty["fromBuffer"] == []


def test_decode_rejects_what_python_rejects(tmp_path):
    # 기대값의 출처: plantimg.app.viewer.decode_outlines 가 ValueError 를 내는 자료(머리가 다름, 끊김, 남는 바이트,
    # 꼭짓점 수 0, 좌표가 i32 밖)는 JS 도 Error 를 던져야 합니다. 틀린 윤곽을 조용히 그리지 않게 하려는 것입니다.
    good = V.encode_outlines({3: (np.array([0, 4, 4, 0]), np.array([0, 0, 3, 3])),
                              9: (np.array([10, 50000, 10]), np.array([10, 10, 60000]))})
    head = b"PLO1" + struct.pack("<I", 1)
    cases = {
        "빈 자료": b"",
        "머리가 짧음": b"PLO",
        "머리가 다름": b"PLO2" + good[4:],
        "끝에 남는 바이트": good + b"\x00",
        "끝 1바이트가 없음": good[:-1],
        "넓은 걸음이 끊김": good[:-4],
        "물체 머리가 끊김": good[:20],
        "물체 수가 실제보다 큼": b"PLO1" + struct.pack("<I", 3) + good[8:],
        "꼭짓점 수 0": head + struct.pack("<IIii", 5, 0, 1, 2),
        "좌표가 i32 를 넘음": head + struct.pack("<IIii", 5, 2, 2 ** 31 - 1, 0) + struct.pack("<hh", 1, 0),
    }
    for name, data in cases.items():
        with pytest.raises(ValueError):
            V.decode_outlines(data)
    payload = {"cases": [[name, b64(data)] for name, data in cases.items()],
               # 꼭짓점 수가 터무니없이 큰 끊긴 자료: 큰 배열을 잡기 전에 끊긴 것을 알아야 합니다(파이썬 쪽은 부르지 않습니다).
               "huge": b64(head + struct.pack("<IIii", 5, 0xFFFFFFFF, 0, 0) + struct.pack("<hh", 1, 1))}
    got = run_js(tmp_path, r"""
const threw = (b64) => { try { V.decodeOutlines(bytes(b64)); return false; } catch (e) { return e instanceof Error; } };
let notBuffer = false;
try { V.decodeOutlines('PLO1'); } catch (e) { notBuffer = e instanceof TypeError; }
out = { cases: input.cases.map(([name, data]) => [name, threw(data)]), huge: threw(input.huge), notBuffer };
""", payload)
    assert got["cases"] == [[name, True] for name in cases]
    assert got["huge"] is True
    assert got["notBuffer"] is True


# ---------------------------------------------------------------------------
# (나) 타일 단계 고르기와 좌표
# ---------------------------------------------------------------------------

def big_levels():
    """가로 14000 × 세로 9900 사진의 단계 정보(서버가 화면에 보내는 것과 같은 함수로 만듭니다)."""
    return V.pyramid_info(V.pyramid_shapes(9900, 14000))


def test_level_sizes_are_the_odd_ones_this_test_needs():
    # 이 시험들이 기대는 사실을 먼저 확인합니다(plantimg.app.viewer 머리말의 예와 같음).
    levels = big_levels()
    assert [(lv["width"], lv["height"]) for lv in levels] == [(14000, 9900), (7000, 4950), (3500, 2475), (1750, 1238),
                                                               (875, 619), (438, 310)]
    assert levels[5]["scale_x"] == 14000 / 438 and levels[5]["scale_x"] < 32      # 31.96…
    assert levels[3]["scale_y"] == 9900 / 1238 and levels[3]["scale_y"] < 8       # 7.9968…


def test_choose_level_uses_scale_not_power_of_two(tmp_path):
    # 규칙의 출처: PHASE4_PLAN 3장 '화면은 지금 배율에 맞는 단계의 보이는 타일만 받습니다' 와 과제의
    # '확대 배율 × devicePixelRatio 에 맞는 단계'. 단계 픽셀 하나가 기기 픽셀 하나보다 크지 않은 단계 가운데 가장 거친 단계입니다.
    levels = big_levels()
    hand = [
        # (배율, 기기 배율, 기대 단계) 손으로 센 값
        (8.0, 1.0, 0), (1.0, 1.0, 0), (0.75, 1.0, 0),
        (0.5, 1.0, 1), (0.25, 1.0, 2), (0.125, 1.0, 3), (0.0625, 1.0, 4),
        # 단계 5 의 배율은 가로 31.9635, 세로 31.9355 입니다. 1/31.98 로 줄이면 단계 5 가 맞습니다(2^5 = 32 로 보면 단계 4 가 됩니다).
        (1 / 31.98, 1.0, 5),
        (1 / 31.95, 1.0, 4),         # 가로 31.9635 가 31.95 보다 커서 아직 단계 4
        (0.001, 1.0, 5),             # 더 줄여도 가장 거친 단계
        # 기기 배율: 화면 배율 150 % 에서 50 % 보기는 기기 픽셀로 75 % 이므로 원본 단계
        (0.5, 1.5, 0), (1 / 3, 1.5, 1), (0.25, 2.0, 1), (0.4, 1.25, 1), (0.1, 1.25, 3),
    ]
    rng = np.random.default_rng(7)
    grid = [(float(z), float(d)) for z in np.exp(rng.uniform(np.log(0.01), np.log(8), 200)) for d in (1.0, 1.25, 1.5, 2.0)]

    def expected(zoom, dpr):
        ok = [lv["level"] for lv in levels if max(lv["scale_x"], lv["scale_y"]) * zoom * dpr <= 1 + 1e-9]
        return max(ok) if ok else 0

    got = run_js(tmp_path, r"""
out = { hand: input.hand.map(([z, d]) => V.chooseLevel(input.levels, z, d)),
        grid: input.grid.map(([z, d]) => V.chooseLevel(input.levels, z, d)) };
""", {"levels": levels, "hand": [[z, d] for z, d, _ in hand], "grid": grid})
    assert got["hand"] == [lv for _, _, lv in hand]
    assert [expected(z, d) for z, d, _ in hand] == [lv for _, _, lv in hand]      # 손으로 센 값과 규칙이 같은지
    assert got["grid"] == [expected(z, d) for z, d in grid]


def test_tile_rect_covers_the_photo_exactly(tmp_path):
    # 기대값의 출처: plantimg.app.viewer 머리말. 단계 L 의 타일 (tx, ty) 는 그 단계의 [tx·512, (tx+1)·512) 열이고
    # 가장자리 타일은 남은 만큼만 있습니다. 단계 픽셀 x 는 원본의 [x·scale_x, (x+1)·scale_x) 입니다.
    levels = big_levels()
    got = run_js(tmp_path, r"""
out = input.levels.map((lv) => {
  const rows = [];
  for (let ty = 0; ty < lv.rows; ty++) for (let tx = 0; tx < lv.cols; tx++) {
    const r = V.tileRect(lv, tx, ty);
    rows.push([tx, ty, r.x, r.y, r.w, r.h, r.pw, r.ph]);
  }
  return { rows, corner: V.levelToImage(lv, lv.width, lv.height) };
});
""", {"levels": levels})
    for lv, res in zip(levels, got):
        assert len(res["rows"]) == lv["cols"] * lv["rows"]
        for tx, ty, x, y, w, h, pw, ph in res["rows"]:
            epw = min(512, lv["width"] - tx * 512)
            eph = min(512, lv["height"] - ty * 512)
            assert (pw, ph) == (epw, eph)
            assert x == pytest.approx(tx * 512 * lv["scale_x"], abs=1e-6)
            assert y == pytest.approx(ty * 512 * lv["scale_y"], abs=1e-6)
            assert w == pytest.approx(epw * lv["scale_x"], abs=1e-6)
            assert h == pytest.approx(eph * lv["scale_y"], abs=1e-6)
            if tx == lv["cols"] - 1:
                assert x + w == pytest.approx(14000, abs=1e-6)      # 오른쪽 끝 타일은 사진 오른쪽 끝에서 끝납니다
            if ty == lv["rows"] - 1:
                assert y + h == pytest.approx(9900, abs=1e-6)
        assert res["corner"] == pytest.approx([14000, 9900], abs=1e-6)
    # 2^L 로 놓았다면 단계 5 의 타일 하나는 14016 × 9920 이 되어 사진보다 16·20 px 큽니다(PHASE4_PLAN 21장 3번).
    tx, ty, x, y, w, h, pw, ph = got[5]["rows"][0]
    assert (pw, ph) == (438, 310)
    assert (w, h) == pytest.approx((14000, 9900), abs=1e-6)
    assert (pw * 2 ** 5, ph * 2 ** 5) == (14016, 9920)


def test_tile_pixel_sizes_match_server_tiles(tmp_path):
    # 기대값의 출처: 서버가 실제로 자르는 타일(plantimg.app.viewer.get_tile)의 크기. 홀수 크기 사진을 씁니다.
    image = np.zeros((1301, 2075, 3), np.uint8)
    pyramid = V.build_pyramid(image)
    info = V.pyramid_info(pyramid)
    # 반씩 올림: 2075×1301 → 1038×651 → 519×326 → 260×163(가로·세로가 모두 512 이하가 될 때까지).
    assert [(lv["width"], lv["height"]) for lv in info] == [(2075, 1301), (1038, 651), (519, 326), (260, 163)]
    got = run_js(tmp_path, r"""
out = input.levels.map((lv) => {
  const rows = [];
  for (let ty = 0; ty < lv.rows; ty++) for (let tx = 0; tx < lv.cols; tx++) {
    const r = V.tileRect(lv, tx, ty);
    rows.push([tx, ty, r.pw, r.ph]);
  }
  return rows;
});
""", {"levels": info})
    for lv, rows in zip(info, got):
        assert len(rows) == lv["cols"] * lv["rows"]
        for tx, ty, pw, ph in rows:
            tile = V.get_tile(pyramid, lv["level"], tx, ty)
            assert (pw, ph) == (tile.shape[1], tile.shape[0])


def test_visible_tiles_use_scale(tmp_path):
    # 기대값의 출처: 타일마다 덮는 원본 사각형(위 시험과 같은 정의)을 보는 범위와 하나하나 견준 것(모두 세어 봄).
    levels = big_levels()
    rng = np.random.default_rng(11)
    rects = []
    for _ in range(300):
        x0 = float(rng.uniform(-3000, 15000))
        y0 = float(rng.uniform(-3000, 11000))
        rects.append([int(rng.integers(0, len(levels))), x0, y0, x0 + float(rng.uniform(1, 6000)), y0 + float(rng.uniform(1, 4000))])
    # 단계 3(1750×1238, 세로 배율 7.9968): 타일 2행은 원본 세로 1024 × 7.9968 = 8188.69 에서 시작합니다.
    # 세로 8189~8191 만 보면 2행만 있어야 합니다. 2^3 = 8 로 놓으면 2행이 8192 에서 시작해 1행을 고르게 됩니다.
    rects.append([3, 100.0, 8189.0, 200.0, 8191.0])
    # 사진 밖
    rects.append([0, 14000.5, 10.0, 14100.0, 20.0])
    rects.append([2, -50.0, -50.0, -1.0, -1.0])
    rects.append([5, 0.0, 9900.0, 100.0, 9950.0])

    def expected(li, x0, y0, x1, y1):
        lv = levels[li]
        out = []
        for ty in range(lv["rows"]):
            for tx in range(lv["cols"]):
                tx0 = tx * 512 * lv["scale_x"]
                ty0 = ty * 512 * lv["scale_y"]
                tx1 = min((tx + 1) * 512, lv["width"]) * lv["scale_x"]
                ty1 = min((ty + 1) * 512, lv["height"]) * lv["scale_y"]
                if tx0 < x1 and tx1 > x0 and ty0 < y1 and ty1 > y0:
                    out.append([tx, ty])
        return out

    got = run_js(tmp_path, r"""
out = input.rects.map(([li, x0, y0, x1, y1]) => V.visibleTiles(input.levels[li], x0, y0, x1, y1).map((t) => [t.tx, t.ty]));
""", {"levels": levels, "rects": rects})
    for rect, tiles in zip(rects, got):
        assert sorted(tiles) == sorted(expected(*rect)), "보는 범위 %r" % (rect,)
    assert got[300] == [[0, 2]]
    assert got[301] == [] and got[302] == [] and got[303] == []


def test_coordinates_and_zoom_helpers(tmp_path):
    got = run_js(tmp_path, r"""
const view = { zoom: 8, x: 100, y: 50 };
out = {
  corner: V.imageToScreen(view, 100, 50),
  centre: V.imageToScreen(view, 100.5, 50.5),
  nextPixel: V.imageToScreen(view, 101, 51),
  back: V.screenToImage(view, 4, 4),
  round: V.screenToImage({ zoom: 0.37, x: -12.5, y: 801.25 }, ...V.imageToScreen({ zoom: 0.37, x: -12.5, y: 801.25 }, 4321.5, 987.25)),
  fitBig: V.fitZoom(14000, 9900, 1440, 861, 16),
  fitSmall: V.fitZoom(300, 200, 1440, 861, 16),
  clampSmall: V.clampView(0.5, 123, -77, 1000, 800, 1440, 861, 16),
  clampLow: V.clampView(2, -100, -100, 1000, 800, 1440, 861, 16),
  clampHigh: V.clampView(2, 500, 700, 1000, 800, 1440, 861, 16),
  clampKeep: V.clampView(2, 100, 200, 1000, 800, 1440, 861, 16),
  steps: V.ZOOM_STEPS,
  up: [0.6264, 0.75, 1, 7, 8].map((z) => V.nextZoomStep(z, 1, 0.6264, 8)),
  down: [8, 1, 0.75, 0.6264, 0.7].map((z) => V.nextZoomStep(z, -1, 0.6264, 8)),
  lod: input.zooms.map((z) => [V.lodForZoom(z), V.lodTolerance(V.lodForZoom(z))]),
  fits: [V.labelFits(20, 16, 10, 100, 30, 1), V.labelFits(20, 16, 10, 100, 30, 0.5), V.labelFits(40, 16, 30, 30, 35, 1)],
};
""", {"zooms": [8, 2, 1, 0.999, 0.75, 0.51, 0.5, 0.3, 0.25, 0.1, 0.0592, 0.01]})
    # 좌표 약속(plantimg.app.viewer 머리말): 픽셀 (c, r) 은 [c, c+1) × [r, r+1), 번호 자리는 픽셀 중심 (c+0.5, r+0.5).
    # 800 % 에서 보이는 왼쪽 위가 (100, 50) 이면 픽셀 (100, 50) 은 화면 [0, 8) × [0, 8) 이고 중심은 (4, 4) 입니다(손으로 센 값).
    assert got["corner"] == [0, 0]
    assert got["centre"] == [4, 4]
    assert got["nextPixel"] == [8, 8]
    assert got["back"] == [100.5, 50.5]
    assert got["round"] == pytest.approx([4321.5, 987.25], abs=1e-9)
    # 맞춤 배율: 사진 전체가 여백 16 px 을 두고 보이는 배율이고 100 % 를 넘기지 않습니다. min(1408/14000, 829/9900) = 829/9900.
    assert got["fitBig"] == pytest.approx(829 / 9900, rel=1e-12)
    assert got["fitSmall"] == 1
    # 사진이 화면보다 작으면 가운데: −(1440 − 500) / (2 × 0.5) = −940, −(861 − 400) / (2 × 0.5) = −461.
    assert got["clampSmall"] == pytest.approx([-940, -461])
    # 화면보다 크면 여백 16 px 까지만: 가로 [−16/2, 1000 − (1440 − 16)/2] = [−8, 288], 세로 [−8, 800 − 845/2] = [−8, 377.5].
    assert got["clampLow"] == pytest.approx([-8, -8])
    assert got["clampHigh"] == pytest.approx([288, 377.5])
    assert got["clampKeep"] == pytest.approx([100, 200])
    # 확대 단계의 출처: ImageJ 1.54p ij/gui/ImageCanvas.java 의 zoomLevels. 이 도구는 800 % 까지입니다.
    imagej = [1 / 72.0, 1 / 48.0, 1 / 32.0, 1 / 24.0, 1 / 16.0, 1 / 12.0, 1 / 8.0, 1 / 6.0, 1 / 4.0, 1 / 3.0, 1 / 2.0,
              0.75, 1.0, 1.5, 2.0, 3.0, 4.0, 6.0, 8.0, 12.0, 16.0, 24.0, 32.0]
    assert got["steps"] == pytest.approx([z for z in imagej if z <= 8], rel=1e-15)
    assert got["up"] == [0.75, 1, 1.5, 8, 8]                 # 지금보다 큰 첫 단계, 800 % 에서 멈춤
    assert got["down"] == [6, 0.75, 0.6264, 0.6264, 0.6264]  # 지금보다 작은 첫 단계, 맞춤 배율에서 멈춤
    # 단순화: 배율 1 이상은 그대로(허용 거리 0), 1 미만은 화면에서 0.25 px 보다 크고 0.5 px 이하(viewer.js lodTolerance 머리말).
    for zoom, (lod, tol) in zip([8, 2, 1, 0.999, 0.75, 0.51, 0.5, 0.3, 0.25, 0.1, 0.0592, 0.01], got["lod"]):
        if zoom >= 1:
            assert (lod, tol) == (0, 0)
        else:
            assert lod >= 1
            assert 0.25 < tol * zoom <= 0.5 + 1e-12, "배율 %r 에서 화면 허용 거리 %r" % (zoom, tol * zoom)
    # 번호 알약: 알약(20×16)이 물체 두께(번호 자리에서 윤곽까지 10 px 의 2배)에 들어가면 보이고, 50 % 로 줄이면 숨깁니다.
    # 알약 너비 40 이 경계 상자의 긴 변 35 보다 크면 숨깁니다(PHASE4_PLAN 2.4 '알약이 물체보다 크면 숨김').
    assert got["fits"] == [True, False, False]


# ---------------------------------------------------------------------------
# (다) 누른 자리의 물체
# ---------------------------------------------------------------------------

def nested_scene():
    """겹친 물체가 있는 작은 라벨 영상(120×170).

    1: 가는 네모 고리(바깥 60×60, 두께 2). 2: 고리 1 의 구멍 안 네모 고리(40×40, 두께 6). 3: 고리 2 의 구멍 안 타원.
    4: 따로 떨어진 타원. 5: 오른쪽이 트인 ㄷ 자. 6: ㄷ 자의 트인 곳 안 물체(구멍 안이 아님). 7: 1픽셀 물체. 8: 가장자리 물체.
    """
    lab = np.zeros((120, 170), np.int32)
    yy, xx = np.mgrid[0:120, 0:170]
    lab[10:70, 10:70] = 1
    lab[12:68, 12:68] = 0
    lab[20:60, 20:60] = 2
    lab[26:54, 26:54] = 0
    lab[((xx - 39.5) / 9.0) ** 2 + ((yy - 39.5) / 6.0) ** 2 <= 1] = 3
    lab[((xx - 110.5) / 22.0) ** 2 + ((yy - 30.5) / 11.0) ** 2 <= 1] = 4
    lab[80:112, 20:70] = 5
    lab[88:104, 30:70] = 0
    lab[92:100, 40:60] = 6
    lab[100, 120] = 7
    lab[0:6, 150:170] = 8
    return lab


def scene_payload(lab):
    polys = outline_polygons(lab)
    rows = [{"label": g["label"], "bbox": [int(v) for v in g["bbox"]], "anchor": [float(v) for v in g["anchor"]],
             "area_px": int(g["area_px"]), "mark": "", "user_excluded": False} for g in V.object_geometry(lab)]
    return {"rows": rows, "outlines": b64(V.encode_outlines(polys)), "w": int(lab.shape[1]), "h": int(lab.shape[0])}


_HIT_JS = r"""
const map = V.decodeOutlines(bytes(input.outlines));
const items = V.prepareObjects(input.rows, map);
const grid = V.buildGrid(items);
const hit = [];
let sameWithoutGrid = true;
for (let r = 0; r < input.h; r++) for (let c = 0; c < input.w; c++) {
  const a = V.hitTest(items, c + 0.5, r + 0.5, 0, grid);
  if (a !== V.hitTest(items, c + 0.5, r + 0.5, 0, null)) sameWithoutGrid = false;
  hit.push(a === null ? 0 : a);
}
out = {
  hit, sameWithoutGrid,
  labels: items.map((o) => o.label),
  polyArea: items.map((o) => o.polyArea),
  depths: Array.from(V.nestingDepths(items, grid)),
  near: (input.near || []).map(([x, y, tol]) => V.hitTest(items, x, y, tol, grid)),
};
"""


def test_click_picks_the_smallest_object_under_the_point(tmp_path):
    lab = nested_scene()
    labels = sorted(int(v) for v in np.unique(lab) if v)
    filled = {k: ndimage.binary_fill_holes(lab == k) for k in labels}
    area = {k: int(filled[k].sum()) for k in labels}
    # 기대값의 출처: 라벨 영상. 픽셀 중심을 누르면 그 픽셀의 물체가 나와야 합니다. 배경 픽셀은, 구멍을 메운 물체(바깥 윤곽이
    # 두른 곳, scipy.ndimage.binary_fill_holes) 가운데 그 픽셀을 덮는 가장 작은 것이고, 없으면 0(아무것도 아님)입니다.
    expected = np.zeros(lab.shape, np.int64)
    best = np.full(lab.shape, np.iinfo(np.int64).max)
    for k in labels:
        take = filled[k] & (area[k] < best)
        expected[take] = k
        best[take] = area[k]
    assert np.array_equal(expected[lab > 0], lab[lab > 0])            # 물체 픽셀의 기대값은 라벨 그대로입니다
    # 이 장면이 '픽셀 수가 가장 작은 물체'와 '가장 작은 윤곽'을 가르는지: 가는 고리 1 은 안쪽 고리 2 보다 픽셀 수가 적습니다.
    px = {g["label"]: g["area_px"] for g in V.object_geometry(lab)}
    assert px[1] < px[2] and area[1] > area[2]

    payload = scene_payload(lab)
    payload["near"] = [
        # (x, y, 허용 거리) 손으로 센 값. 물체 7 은 픽셀 (120, 100) 하나, 곧 [120, 121] × [100, 101] 입니다.
        [118.5, 100.5, 1.0],     # 왼쪽으로 1.5 떨어짐: 허용 1 이면 아무것도 아님
        [118.5, 100.5, 2.0],     # 허용 2 면 물체 7
        [120.5, 100.5, 0.0],     # 안
        [19.5, 40.5, 3.0],       # 고리 1 의 구멍 안이고 고리 2 에서 0.5 떨어짐: 안에 든 물체(1)가 먼저입니다
        [75.0, 96.0, 3.0],       # ㄷ 자(5)의 트인 곳 밖 5 px: 5 의 윤곽(오른쪽 끝 70)에서 5 → 아무것도 아님
        [72.0, 82.0, 3.0],       # 5 의 윗가지 오른쪽 끝(70)에서 2 → 물체 5
    ]
    got = run_js(tmp_path, _HIT_JS, payload)
    hit = np.array(got["hit"], np.int64).reshape(lab.shape)
    wrong = np.argwhere(hit != expected)
    assert wrong.size == 0, "다른 픽셀 %d개. 처음: (행, 열) %s, JS %d, 기대 %d" % (
        len(wrong), tuple(wrong[0]), hit[tuple(wrong[0])], expected[tuple(wrong[0])])
    assert got["sameWithoutGrid"] is True                              # 격자는 빨리 찾으려는 것일 뿐 답을 바꾸지 않습니다
    assert got["labels"] == labels
    # 바깥 윤곽이 두른 넓이 = 구멍을 메운 픽셀 수(plantimg.measure.outline_polygons 머리말).
    assert got["polyArea"] == [area[k] for k in labels]
    # 겹친 깊이: 손으로 센 값(1 ⊃ 2 ⊃ 3, 나머지는 겹치지 않음. 6 은 5 의 구멍이 아니라 트인 곳에 있습니다).
    assert got["depths"] == [0, 1, 2, 0, 0, 0, 0, 0]
    assert got["near"] == [None, 7, 7, 1, None, 5]


def test_click_matches_labels_on_analyzed_like_blobs(tmp_path):
    # 붙어 있는 물체와 모양이 고르지 않은 물체: 무작위 타원을 겹쳐 그린 라벨 영상에서 모든 물체 픽셀을 눌러 봅니다.
    # 기대값의 출처: 라벨 영상 그대로.
    rng = np.random.default_rng(5)
    lab = np.zeros((160, 220), np.int32)
    yy, xx = np.mgrid[0:160, 0:220]
    for _ in range(40):
        cx, cy = rng.uniform(10, 210), rng.uniform(10, 150)
        a, b, t = rng.uniform(4, 16), rng.uniform(3, 9), rng.uniform(0, np.pi)
        u = (xx - cx) * np.cos(t) + (yy - cy) * np.sin(t)
        v = -(xx - cx) * np.sin(t) + (yy - cy) * np.cos(t)
        lab[(u / a) ** 2 + (v / b) ** 2 <= 1] = 1
    lab, count = ndimage.label(lab, structure=np.ones((3, 3), int))      # 8-연결 한 덩어리가 물체 하나
    assert count >= 10
    got = run_js(tmp_path, _HIT_JS, scene_payload(lab))
    hit = np.array(got["hit"], np.int64).reshape(lab.shape)
    assert np.array_equal(hit[lab > 0], lab[lab > 0])
    assert got["sameWithoutGrid"] is True


# ---------------------------------------------------------------------------
# 단순화 윤곽(배율 1 미만에서 그리는 것)
# ---------------------------------------------------------------------------

def _distance_to_polygon(px, py, xs, ys):
    """점들 (px, py) 에서 닫힌 다각형 (xs, ys) 의 둘레까지 가장 짧은 거리(파이썬으로 따로 계산)."""
    ax = np.asarray(xs, float)
    ay = np.asarray(ys, float)
    bx = np.roll(ax, -1)
    by = np.roll(ay, -1)
    dx = (bx - ax)[None, :]
    dy = (by - ay)[None, :]
    qx = np.asarray(px, float)[:, None] - ax[None, :]
    qy = np.asarray(py, float)[:, None] - ay[None, :]
    length = dx * dx + dy * dy
    t = np.where(length > 0, (qx * dx + qy * dy) / np.where(length > 0, length, 1), 0.0)
    t = np.clip(t, 0, 1)
    return np.sqrt((qx - t * dx) ** 2 + (qy - t * dy) ** 2).min(axis=1)


def test_simplified_outline_stays_within_tolerance(tmp_path):
    # 약속(viewer.js simplifyOutline 머리말): 원래 꼭짓점은 모두 돌려준 다각형에서 tol 안에 있고, 꼭짓점은 원래 것 가운데에서
    # 고릅니다. 물체가 tol/2 보다 작으면 경계 상자의 네 꼭짓점을 줄 수 있습니다(작은 물체가 화면에서 사라지지 않게).
    # 거리는 여기서 파이썬으로 따로 계산합니다. 윤곽은 엔진의 outline_polygons 가 준 것입니다.
    lab = np.zeros((420, 640), np.int32)
    yy, xx = np.mgrid[0:420, 0:640]
    t = np.deg2rad(28)
    u = (xx - 200.5) * np.cos(t) + (yy - 150.5) * np.sin(t)
    v = -(xx - 200.5) * np.sin(t) + (yy - 150.5) * np.cos(t)
    lab[(u / 150.0) ** 2 + (v / 65.0) ** 2 <= 1] = 1                    # 큰 타원(현미 한 알 크기)
    lab[300:400, 20:300] = 2
    lab[320:380, 60:300] = 0                                            # ㄷ 자
    for i in range(80):
        lab[300 + i, 400 + i:402 + i] = 3                               # 한 픽셀 굵기의 비스듬한 선
    lab[40:44, 500:504] = 4                                             # 작은 네모(꼭짓점 4개)
    polys = outline_polygons(lab)
    tols = [0, 0.25, 0.5, 1, 2, 4, 5, 8, 16, 40, 400]
    payload = {"polys": [[int(k), xs.tolist(), ys.tolist()] for k, (xs, ys) in polys.items()], "tols": tols}
    got = run_js(tmp_path, r"""
out = input.polys.map(([label, xs, ys]) => {
  const a = Int32Array.from(xs), b = Int32Array.from(ys);
  return input.tols.map((tol) => { const s = V.simplifyOutline(a, b, tol); return [Array.from(s.xs), Array.from(s.ys)]; });
});
""", payload)
    seen_box = set()
    for (label, (xs, ys)), per_tol in zip(polys.items(), got):
        original = list(zip(xs.tolist(), ys.tolist()))
        for tol, (sx, sy) in zip(tols, per_tol):
            where = "물체 %d, tol %r" % (label, tol)
            assert len(sx) == len(sy) >= 2, where
            assert len(sx) <= len(original), where
            if tol == 0:
                assert list(zip(sx, sy)) == original, where            # 0 이면 그대로
                continue
            # 원래 꼭짓점의 부분열인지(순서를 지키며 고른 것인지). 아니라면 tol/2 보다 작은 물체의 경계 상자여야 합니다.
            it = iter(original)
            if not all(any(p == q for q in it) for p in zip(sx, sy)):
                x0, x1, y0, y1 = int(xs.min()), int(xs.max()), int(ys.min()), int(ys.max())
                assert list(zip(sx, sy)) == [(x0, y0), (x1, y0), (x1, y1), (x0, y1)], where
                assert max(x1 - x0, y1 - y0) < tol / 2, where
                seen_box.add(label)
            # 원래 꼭짓점이 모두 tol 안인지
            far = _distance_to_polygon(xs, ys, sx, sy).max()
            assert far <= tol + 1e-9, "%s: 가장 먼 꼭짓점이 %.4f 떨어져 있습니다." % (where, far)
        if label == 1:
            counts = [len(s[0]) for s in per_tol]
            assert counts[0] == len(original) and max(counts) == counts[0]
            # 큰 타원은 화면 0.5 px(25 % 보기에서 tol 2)만 허용해도 꼭짓점이 절반 아래로 줄어야 그리기가 가벼워집니다.
            assert len(per_tol[tols.index(2)][0]) < len(original) / 2
    # 허용 거리 400 에서는 비스듬한 선(3, 길이 80)이 경계 상자로 바뀌는 길도 지나갑니다.
    assert 3 in seen_box


# ---------------------------------------------------------------------------
# node 가 없을 때(검증 R1-07)
# ---------------------------------------------------------------------------

def test_without_node_skips_unless_browser_is_required(tmp_path, monkeypatch):
    """node 가 없으면 node 를 쓰는 시험은 건너뜁니다. PLANTIMG_REQUIRE_BROWSER=1 이면 건너뛰지 않고 실패합니다.
    이 시험은 node 가 있든 없든 돕니다(node 를 찾지 못한 것처럼 꾸며서 봅니다)."""
    import sys
    monkeypatch.setattr(sys.modules[__name__], "NODE", None)
    monkeypatch.delenv(REQUIRE_BROWSER, raising=False)
    with pytest.raises(pytest.skip.Exception) as skipped:
        run_js(tmp_path, "out = 1;")
    assert NO_NODE in str(skipped.value)
    monkeypatch.setenv(REQUIRE_BROWSER, "1")
    with pytest.raises(pytest.fail.Exception) as failed:
        run_js(tmp_path, "out = 1;")
    assert NO_NODE in str(failed.value) and "건너뛰지 않습니다" in str(failed.value)
    monkeypatch.setenv(REQUIRE_BROWSER, "0")
    with pytest.raises(pytest.skip.Exception):
        run_js(tmp_path, "out = 1;")
    assert list(tmp_path.iterdir()) == [], "node 가 없으면 임시 파일도 만들지 않습니다"
