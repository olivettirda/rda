"""Phase 7 명령줄 시험(DESIGN_P7 7.3): python -m plantimg.batch. 사진은 모두 합성 사진입니다(실제 사진이 아닙니다).
--out 은 늘 임시 폴더입니다(저장소의 results 에 쓰지 않음).
"""

import os
import shutil
import signal
import subprocess
import sys
import threading
import time

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import batch_scenes as S  # noqa: E402

from plantimg import batch as B  # noqa: E402
from plantimg import export  # noqa: E402
from plantimg.app import paths  # noqa: E402
from plantimg.app import regions as region_files  # noqa: E402
from plantimg.app.__main__ import REQUIRED_MODULES, missing_packages  # noqa: E402

UNREADABLE = "이 파일을 사진으로 읽지 못했습니다."
NO_SCALE_MIXED = ("파일에 해상도가 없어 다른 사진과 단위(mm)가 맞지 않습니다.",
                  "--dpi 로 해상도를 주거나 이 사진을 다른 폴더로 옮겨 주십시오.")
SEED_ORDER = ["배경", "투명부", "백색부"]
WINDOWS = sys.platform.startswith("win")


@pytest.fixture(scope="module")
def run100(tmp_path_factory):
    """7.1 폴더(100장 + 깨진 둘 + 빈 사진 + 메모)를 seed_shape 로 한 번 돌림."""
    base = tmp_path_factory.mktemp("백 장")
    info = S.make_folder(base, n=100)
    out = os.path.join(str(base), "결과")
    t = time.perf_counter()
    rc, text = S.run_cli([info["folder"], "--recipe", "seed_shape", "--out", out])
    seconds = time.perf_counter() - t
    print("명령줄 100장(+깨진 둘·빈 사진) 걸린 시간: %.1f 초, 종료 %d" % (seconds, rc))
    return {"info": info, "out": out, "rc": rc, "text": text, "seconds": seconds}


def test_100장_무인_처리(run100):
    assert run100["rc"] == 1, run100["text"]
    lines = run100["text"].splitlines()
    assert lines[0] == "사진 폴더: %s" % run100["info"]["folder"]
    assert lines[1] == "레시피: 종자 형태(seed_shape)"
    assert lines[2] == "결과 상위 폴더: %s" % run100["out"]
    assert "열지 않음 · 메모.txt · 사진 파일이 아닙니다." in lines
    assert "사진 103장을 차례로 분석합니다." in lines
    progress = [ln for ln in lines if ln.startswith("[")]
    assert len(progress) == 103
    assert progress[0] == "[  1/103] 깨진 사진.png  실패 · " + UNREADABLE
    assert progress[1] == "[  2/103] 빈 사진 (0바이트).png  실패 · " + UNREADABLE
    assert progress[2].startswith("[  3/103] 빈 사진 (물체 없음).png  분석함 · 물체 0개 · ")
    assert progress[3].startswith("[  4/103] 현미 (001).png  분석함 · 물체 6개 · ") and progress[3].endswith("초")
    assert progress[-1].startswith("[103/103] 현미 (100).png  분석함 · ")
    assert any(ln.startswith("분석 101장, 실패 2장, 걸린 시간 ") for ln in lines)
    assert "!" not in run100["text"]
    folder = S.only_folder(run100["out"])
    assert "결과 폴더: %s" % folder in lines
    assert "실패 목록: %s" % os.path.join(folder, "실패_목록.csv") in lines


def test_결과물_구조(run100):
    from plantimg.api import read_image
    folder = S.only_folder(run100["out"])
    names = set(os.listdir(folder))
    assert {"개체별_결과.csv", "개체별_결과.xlsx", "개체별_결과_서식.xlsx", "분석조건.json", "실패_목록.csv",
            "QA"} <= names
    with open(os.path.join(folder, "개체별_결과.csv"), "rb") as f:
        data = f.read()
    assert data.startswith(b"\xef\xbb\xbf") and b"\r\n" in data
    assert read_image(os.path.join(folder, "QA", "현미 (001)_QA.jpg")).ndim == 3
    assert len(os.listdir(os.path.join(folder, "QA"))) == 101
    for book in ("개체별_결과.xlsx", "개체별_결과_서식.xlsx"):
        sheets = S.read_book(os.path.join(folder, book))
        assert len(sheets) == 3
        s3 = {(r[0], r[1]): r[2] for r in sheets[2][1:]}
        assert s3[("(공통)", "일괄 처리")] == "폴더 전체(python -m plantimg.batch)"
        assert s3[("(공통)", "일괄 처리 실패 사진 수")] == 2
    d = S.read_json(folder)
    batch = d["batch"]
    assert batch["mode"] == "folder" and batch["recipe_arg"] == "seed_shape" and batch["dpi"] is None
    assert batch["total"] == 103 and batch["analyzed"] == 101 and batch["stopped"] is False
    assert batch["rerun_of"] is None and batch["source"] == run100["info"]["folder"]
    assert [f["code"] for f in batch["failed"]] == ["unreadable", "unreadable"]
    files = d["output"]["files"]
    assert files.index("실패_목록.csv") == files.index("분석조건.json") - 1
    assert len(d["images"]) == 101


def test_실패_목록_CSV(run100):
    folder = S.only_folder(run100["out"])
    rows, data = S.read_csv_rows(os.path.join(folder, "실패_목록.csv"))
    assert data.startswith(b"\xef\xbb\xbf") and data.count(b"\r\n") == 3
    assert rows[0] == ["파일 이름", "폴더", "까닭 코드", "까닭", "권고"]
    assert [r[0] for r in rows[1:]] == ["깨진 사진.png", "빈 사진 (0바이트).png"]
    assert [r[2] for r in rows[1:]] == ["unreadable", "unreadable"]           # no_scale_mixed 가 아님(C-05)
    assert [r[3] for r in rows[1:]] == [UNREADABLE, UNREADABLE]
    assert all(r[1] == run100["info"]["folder"] for r in rows[1:])


def test_실패가_없으면_실패_목록은_머리글만이고_SPEC_도_같다(tmp_path):
    """검증 재수정 N2: 실패가 0장이어도 명령줄 결과에는 머리글만 든 실패_목록.csv 가 있고(설계 4.6·4.8),
    SPEC 11장 표도 그렇게 적혀 있어야 합니다."""
    info = S.make_folder(tmp_path, n=2, extras=False)
    out = tmp_path / "결과"
    rc, text = S.run_cli([info["folder"], "--recipe", "seed_shape", "--out", out])
    assert rc == 0, text
    rows, data = S.read_csv_rows(os.path.join(S.only_folder(out), "실패_목록.csv"))
    assert rows == [["파일 이름", "폴더", "까닭 코드", "까닭", "권고"]] and data.count(b"\r\n") == 1
    with open(os.path.join(S.ROOT, "docs", "SPEC.md"), encoding="utf-8") as f:
        row = [ln for ln in f.read().splitlines() if ln.startswith("| `실패_목록.csv` |")]
    assert len(row) == 1
    assert "실패한 사진이 있을 때만" not in row[0] and "머리글만" in row[0], row[0]


def test_모두_실패면_실패_목록만(tmp_path):
    info = S.make_folder(tmp_path, n=0)
    os.remove(os.path.join(info["folder"], info["empty"]))
    out = tmp_path / "결과"
    rc, text = S.run_cli([info["folder"], "--recipe", "seed_shape", "--out", out])
    assert rc == 4, text
    folder = S.only_folder(out)
    assert os.listdir(folder) == ["실패_목록.csv"]
    rows, _ = S.read_csv_rows(os.path.join(folder, "실패_목록.csv"))
    assert [r[2] for r in rows[1:]] == ["unreadable", "unreadable"]
    assert "분석 0장, 실패 2장, 걸린 시간 " in text


def test_사진이_없으면_폴더를_만들지_않는다(tmp_path):
    empty = tmp_path / "빈 폴더"
    empty.mkdir()
    (empty / "메모.txt").write_text("사진이 아닙니다.", encoding="utf-8")
    out = tmp_path / "결과"
    rc, text = S.run_cli([empty, "--recipe", "seed_shape", "--out", out])
    assert rc == 4, text
    assert "분석할 사진이 없습니다." in text
    assert not out.exists() or os.listdir(out) == []


def test_하위_폴더에만_사진이_있으면_열지_않은_까닭을_적는다(tmp_path):
    """검증 재수정 N3: 하위 폴더에만 사진이 있으면 '분석할 사진이 없습니다' 앞에 하위 폴더를 열지 않았다는 줄을 적습니다."""
    top = tmp_path / "위 폴더"
    top.mkdir()
    info = S.make_folder(top, n=1, extras=False)
    out = tmp_path / "결과"
    rc, text = S.run_cli([top, "--recipe", "seed_shape", "--out", out])
    assert rc == 4, text
    lines = text.splitlines()
    sub = os.path.relpath(info["folder"], str(top)).split(os.sep)[0]
    want = [ln for ln in lines if ln.startswith("열지 않음 · %s · " % sub)]
    assert want == ["열지 않음 · %s · 폴더 안의 폴더는 열지 않습니다." % sub], text
    assert not [ln for ln in lines if ln.startswith("열지 않음 · 위 폴더 · ")], text   # 아래 글과 뜻이 같은 줄은 없음
    assert lines.index(want[0]) < lines.index("분석할 사진이 없습니다."), text
    assert not out.exists() or os.listdir(out) == []


def test_모르는_레시피와_표본_없는_레시피(tmp_path):
    info = S.make_folder(tmp_path, n=1, extras=False)
    out = tmp_path / "결과"
    rc, text = S.run_cli([info["folder"], "--recipe", "abc", "--out", out])
    assert rc == 3, text
    lines = text.splitlines()
    assert lines[0] == "레시피 'abc'를 찾지 못했습니다."
    # Phase 11(결정 P11-C): 기본 레시피 넷 뒤에 seed_shape_samples(종자 형태(표본색))가 듦
    assert lines[1] == ("쓸 수 있는 레시피: seed_shape(종자 형태), seed_color(종자 색 비율), leaf_shape(잎 면적·형태), "
                        "leaf_lesion(잎 변색·병반), seed_shape_samples(종자 형태(표본색)), embryo_area(배 면적비), "
                        "stem_section(줄기 단면) 또는 내 레시피 .json 파일 경로를 주십시오.")
    rc, text = S.run_cli([info["folder"], "--recipe", "seed_color", "--out", out])
    assert rc == 3, text
    assert text.splitlines()[-2:] == ["'종자 색 비율' 레시피는 표본색이 있어야 분석할 수 있습니다.",
                                      "화면에서 표본색을 찍고 [내 레시피로 저장]한 뒤 그 .json 파일을 --recipe 로 주십시오."]
    assert not out.exists()


def test_인자_조합이_틀리면_종료_3_이고_도움말은_0(tmp_path):
    info = S.make_folder(tmp_path, n=1, extras=False)
    rc, text = S.run_cli(["--rerun", tmp_path / "없음.json", "--recipe", "seed_shape"])
    assert rc == 3 and "--rerun 은 사진 폴더·--recipe·--dpi·--part-source·--regions 와 함께 쓰지 않습니다." in text
    rc, text = S.run_cli([info["folder"]])
    assert rc == 3 and "--recipe 로 레시피를 주십시오." in text
    rc, text = S.run_cli([info["folder"], "--recipe", "seed_shape", "--dpi", "0"])
    assert rc == 3 and "--dpi 는 0보다 큰 수여야 합니다. 받은 값: 0" in text
    rc, text = S.run_cli([info["folder"], "--recipe", "seed_shape", "--모름"])
    assert rc == 3 and "실행 인자를 읽지 못했습니다." in text and "모르는 인자: --모름" in text
    rc, text = S.run_cli([info["folder"], "--recipe", "seed_shape", "--part-source", "draw", "--out",
                          tmp_path / "결과"])
    assert rc == 3 and "--part-source 는 배 레시피에서만 씁니다." in text
    rc, text = S.run_cli(["--help"])
    assert rc == 0 and "--rerun" in text


def _save_my_recipe(tmp_path, p5):
    """표본이 든 내 레시피 파일(시험이 Session 으로 저장해 만듦)."""
    api = S.client(tmp_path, name="화면 결과")
    try:
        (pid,) = api.open(p5["seed"]["path"])
        S.put_recipe(api, "seed_color", pid)
        api.load(pid)
        S.pick(api, pid, p5["seed"]["points"], SEED_ORDER)
        saved = S.ok(api.post("/api/recipes", {"name": "내 색", "image_id": pid}))["saved"]
        S.put_recipe(api, "user:내 색", pid)
        api.analyze(pid)
        screen = S.export(api)["folder"]
    finally:
        api.session.close()
    return saved["file"], screen


def test_내_레시피_json(tmp_path):
    p5 = S.phase5_scenes(tmp_path / "장면")
    path, screen = _save_my_recipe(tmp_path, p5)
    before = S.tree_state(os.path.dirname(path))
    out = tmp_path / "결과"
    rc, text = S.run_cli([os.path.dirname(p5["seed"]["path"]), "--recipe", path, "--out", out])
    assert rc == 0, text
    folder = S.only_folder(out)
    d = S.read_json(folder)
    assert d["recipe"]["file"]["id"] == "user:내 색" == S.read_json(screen)["recipe"]["file"]["id"]
    assert d["recipe"]["file"] == S.read_json(screen)["recipe"]["file"]
    rows, _ = S.read_csv_rows(os.path.join(folder, "개체별_결과.csv"))
    assert any("L*" in h for h in rows[0])
    assert S.tree_state(os.path.dirname(path)) == before        # 내 레시피 파일은 읽기만 함


def test_레시피를_이름으로_고른다(tmp_path):
    info = S.make_folder(tmp_path, n=2, extras=False)
    rc1, t1 = S.run_cli([info["folder"], "--recipe", "seed_shape", "--out", tmp_path / "가"])
    rc2, t2 = S.run_cli([info["folder"], "--recipe", "종자 형태", "--out", tmp_path / "나"])
    assert rc1 == rc2 == 0, (t1, t2)
    with open(os.path.join(S.only_folder(tmp_path / "가"), "개체별_결과.csv"), "rb") as f1, \
            open(os.path.join(S.only_folder(tmp_path / "나"), "개체별_결과.csv"), "rb") as f2:
        assert f1.read() == f2.read()
    rc, text = S.run_cli([info["folder"], "--recipe", "배 면적비", "--out", tmp_path / "다"])
    assert rc == 3 and "'배 면적비' 레시피는 표본색이 있어야 분석할 수 있습니다." in text      # 이름으로 찾음
    rc, text = S.run_cli([info["folder"], "--recipe", "배 면적", "--out", tmp_path / "다"])
    assert rc == 3 and "레시피 '배 면적'를 찾지 못했습니다." in text and "embryo_area(배 면적비)" in text
    rc, text = S.run_cli([info["folder"], "--recipe", "종자 형태(표본색)", "--out", tmp_path / "라"])
    assert rc == 3 and "'종자 형태(표본색)' 레시피는 표본색이 있어야 분석할 수 있습니다." in text   # 표본이 비어 있음
    names = [r.get("name") for _rid, r in B._builtin_recipes()]
    assert len(names) == 7 and len(set(names)) == 7        # Phase 11: 기본 다섯 + 부분 영역 둘


def test_dpi_와_단위_섞임(tmp_path):
    info = S.make_folder(tmp_path, n=3, no_dpi=(2,))
    out = tmp_path / "결과"
    rc, text = S.run_cli([info["folder"], "--recipe", "seed_shape", "--out", out])
    assert rc == 1, text
    assert "단위가 맞지 않아 뺀 사진 1장" in text
    folder = S.only_folder(out)
    rows, _ = S.read_csv_rows(os.path.join(folder, "실패_목록.csv"))
    got = {r[0]: (r[2], r[3], r[4]) for r in rows[1:]}
    assert got["현미 (002).png"] == ("no_scale_mixed",) + NO_SCALE_MIXED
    assert got["깨진 사진.png"][0] == "unreadable" and got["빈 사진 (0바이트).png"][0] == "unreadable"
    assert len(got) == 3
    assert "현미 (002).png" not in [im["name"] for im in S.read_json(folder)["images"]]
    out2 = tmp_path / "결과 dpi"
    rc, text = S.run_cli([info["folder"], "--recipe", "seed_shape", "--dpi", "600", "--out", out2])
    assert rc == 1, text
    folder = S.only_folder(out2)
    rows, _ = S.read_csv_rows(os.path.join(folder, "실패_목록.csv"))
    assert [r[2] for r in rows[1:]] == ["unreadable", "unreadable"]
    d = S.read_json(folder)
    assert d["batch"]["dpi"] == 600
    im = [im for im in d["images"] if im["name"] == "현미 (002).png"][0]
    assert im["scale"]["source"] == "명령줄 --dpi" and im["scale"]["dpi"] == 600.0


def test_원본_폴더_안을_결과로_주면_막는다(tmp_path):
    info = S.make_folder(tmp_path, n=1, extras=False)
    before = S.tree_state(info["folder"])
    rc, text = S.run_cli([info["folder"], "--recipe", "seed_shape", "--out", os.path.join(info["folder"], "결과")])
    assert rc == 3, text
    assert export.OUT_IN_SOURCE_TEXT["out_under_source"] in text and export.OUT_IN_SOURCE_ADVICE in text
    assert S.tree_state(info["folder"]) == before


def _draw_setup(tmp_path):
    """배 낟알(그리기) 사진 하나가 든 폴더, 그 사진의 영역 파일이 든 영역 폴더, 표본(배경·배유)이 든 내 레시피 파일."""
    p6 = S.phase6_scenes(tmp_path / "장면")
    t = p6["draw"]
    photos = tmp_path / "사진"
    photos.mkdir()
    photo = str(photos / os.path.basename(t["path"]))
    shutil.copy2(t["path"], photo)
    api = S.client(tmp_path, name="화면 결과", regions="영역")
    try:
        (pid,) = api.open(photo)
        S.put_recipe(api, "embryo_area", pid)
        api.load(pid)
        S.pick(api, pid, t["points"], ["배경", "배유"])
        saved = S.ok(api.post("/api/recipes", {"name": "내 배", "image_id": pid}))["saved"]
        S.ok(S.regions_req(api, pid, "set_source", source="draw"))
        api.analyze(pid)
        for rect in t["rects"][:2]:
            S.ok(S.regions_req(api, pid, "add", points=rect["points"]))
    finally:
        api.session.close()
    return str(photos), str(tmp_path / "영역"), saved["file"]


def _embryo_cells(folder):
    rows, _ = S.read_csv_rows(os.path.join(folder, "개체별_결과.csv"))
    col = [j for j, h in enumerate(rows[0]) if h == "배면적_mm2"]
    assert col, rows[0]
    return [r[col[0]] for r in rows[1:]]


def test_원본과_앞_결과와_영역_폴더는_그대로(tmp_path):
    photos, regions, recipe = _draw_setup(tmp_path)
    assert os.listdir(regions)
    snap = {p: S.tree_state(p) for p in (photos, regions)}
    # (가) 보통: --regions 의 영역을 읽어 배를 잼. 영역 폴더·사진 폴더는 그대로
    out = tmp_path / "결과 가"
    rc, text = S.run_cli([photos, "--recipe", recipe, "--part-source", "draw", "--regions", regions, "--out", out])
    assert rc == 0, text
    a = S.only_folder(out)
    assert any(c != "" for c in _embryo_cells(a))
    assert os.listdir(os.path.join(a, "영역"))
    assert {p: S.tree_state(p) for p in (photos, regions)} == snap
    # (나) --regions 가 원본 사진 폴더 안 → 영역 없이 돌고 in_source 글, 그 폴더도 그대로
    inside = os.path.join(photos, "영역")
    shutil.copytree(regions, inside)
    snap = {p: S.tree_state(p) for p in (photos, inside)}
    out = tmp_path / "결과 나"
    rc, text = S.run_cli([photos, "--recipe", recipe, "--part-source", "draw", "--regions", inside, "--out", out])
    assert rc == 0, text
    assert region_files.region_message("in_source") in text
    assert all(c == "" for c in _embryo_cells(S.only_folder(out)))
    assert {p: S.tree_state(p) for p in (photos, inside)} == snap
    shutil.rmtree(inside)
    # (다) --rerun 에 --out 을 앞 결과 폴더 자체·그 안 하위 폴더로 줌 → 종료 3, 아무것도 만들지 않음
    before = S.tree_state(a)
    for bad in (a, os.path.join(a, "영역"), os.path.join(a, "새 폴더")):
        rc, text = S.run_cli(["--rerun", os.path.join(a, "분석조건.json"), "--out", bad])
        assert rc == 3, text
        assert "결과 상위 폴더가 앞 결과 폴더 안에 있습니다." in text
        assert "앞 결과 폴더 밖의 폴더를 --out 으로 주십시오." in text
        assert S.tree_state(a) == before
    # 앞 결과 폴더의 상위(앞 결과를 품은 폴더)는 받음 → 새 결과 폴더 하나가 더 생기고 앞 결과는 그대로
    rc, text = S.run_cli(["--rerun", os.path.join(a, "분석조건.json"), "--out", tmp_path / "결과 가"])
    assert rc == 0, text
    assert S.tree_state(a) == before
    assert len(os.listdir(tmp_path / "결과 가")) == 2


def _reader(proc, lines):
    for raw in proc.stdout:
        lines.append(raw.decode("utf-8", errors="replace").rstrip("\r\n"))


def _wait_for(cond, timeout=60.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(0.02)
    return False


def _release_until(gate, k, lines):
    """관문에서 1 … k-1 번째 사진을 차례로 보내고 k 번째 사진 앞(at_k)에서 기다립니다."""
    for j in range(1, k):
        assert _wait_for(lambda: (gate / ("at_%d" % j)).exists()), lines
        (gate / ("go_%d" % j)).touch()
    assert _wait_for(lambda: (gate / ("at_%d" % k)).exists()), lines


def _gated(tmp_path, n=6):
    info = S.make_folder(tmp_path, n=n, extras=False)
    gate = tmp_path / "관문"
    gate.mkdir()
    out = tmp_path / "결과"
    proc = subprocess.Popen([sys.executable, "-m", "plantimg.batch", info["folder"], "--recipe", "seed_shape",
                             "--out", str(out)], cwd=S.ROOT, env=S.cli_env({"PLANTIMG_BATCH_TEST_GATE": str(gate)}),
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    lines = []
    t = threading.Thread(target=_reader, args=(proc, lines), daemon=True)
    t.start()
    return info, gate, out, proc, lines, t


@pytest.mark.skipif(WINDOWS, reason="Windows 에서는 CTRL_C_EVENT 가 콘솔 그룹 전체에 가서 pytest 를 깨뜨립니다")
def test_한_번_CtrlC_는_지금_사진까지_하고_내보낸다(tmp_path):
    info, gate, out, proc, lines, t = _gated(tmp_path)
    try:
        _release_until(gate, 3, lines)
        proc.send_signal(signal.SIGINT)
        assert _wait_for(lambda: B.TEXT["stop"] in lines), lines
        (gate / "go_3").touch()
        rc = proc.wait(timeout=120)
    finally:
        if proc.poll() is None:
            proc.kill()
    t.join(5)
    assert rc == 5, lines
    assert not (gate / "at_4").exists()
    folder = S.only_folder(out)
    d = S.read_json(folder)
    assert [im["name"] for im in d["images"]] == info["photos"][:3]
    assert d["batch"]["stopped"] is True and d["batch"]["analyzed"] == 3
    assert "남은 사진 3장은 분석하지 않았습니다." in lines
    # 검증 재수정 N4: 분석하지 않은 사진의 이름이 결과 폴더(분석조건.json 의 batch.not_done)에 남습니다
    assert d["batch"]["not_done"] == [{"name": n, "folder": info["folder"]} for n in info["photos"][3:]]


@pytest.mark.skipif(WINDOWS, reason="Windows 에서는 CTRL_C_EVENT 가 콘솔 그룹 전체에 가서 pytest 를 깨뜨립니다")
def test_분석_0장_실패만_있을_때_CtrlC_해도_분석하지_않은_사진_이름이_남는다(tmp_path):
    """검증 재수정 RV-1: 앞 사진들이 모두 실패하고 분석한 사진이 0장일 때 멈추면 분석조건.json 이 없습니다.
    그래도 분석하지 않은 사진의 이름을 콘솔에 한 장 한 줄로 적습니다(결과 폴더에는 실패_목록.csv 만 듭니다)."""
    info = S.make_folder(tmp_path, n=3, extras=False)
    folder = info["folder"]
    # 이름 차례로 앞에 오는 깨진 사진 둘(가 < 나 < 낟). 합성 파일입니다
    with open(os.path.join(folder, "가 깨진 사진.png"), "wb") as f:
        f.write(b"\x89PNG not really")
    open(os.path.join(folder, "나 빈 사진.jpg"), "wb").close()
    gate = tmp_path / "관문"
    gate.mkdir()
    out = tmp_path / "결과"
    proc = subprocess.Popen([sys.executable, "-m", "plantimg.batch", folder, "--recipe", "seed_shape",
                             "--out", str(out)], cwd=S.ROOT, env=S.cli_env({"PLANTIMG_BATCH_TEST_GATE": str(gate)}),
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    lines = []
    t = threading.Thread(target=_reader, args=(proc, lines), daemon=True)
    t.start()
    try:
        _release_until(gate, 2, lines)
        proc.send_signal(signal.SIGINT)
        assert _wait_for(lambda: B.TEXT["stop"] in lines), lines
        (gate / "go_2").touch()
        rc = proc.wait(timeout=120)
    finally:
        if proc.poll() is None:
            proc.kill()
    t.join(5)
    assert rc == 5, lines
    assert "남은 사진 3장은 분석하지 않았습니다." in lines
    for name in info["photos"]:
        assert B.TEXT["not_done_name"] % name in lines, lines
    result = S.only_folder(out)
    assert sorted(os.listdir(result)) == [export.FAILURE_CSV_FILE]


@pytest.mark.skipif(WINDOWS, reason="Windows 에서는 CTRL_C_EVENT 가 콘솔 그룹 전체에 가서 pytest 를 깨뜨립니다")
def test_두_번_CtrlC_는_바로_끝낸다(tmp_path):
    info, gate, out, proc, lines, t = _gated(tmp_path)
    try:
        _release_until(gate, 3, lines)
        proc.send_signal(signal.SIGINT)
        assert _wait_for(lambda: B.TEXT["stop"] in lines), lines
        proc.send_signal(signal.SIGINT)
        rc = proc.wait(timeout=60)
    finally:
        if proc.poll() is None:
            proc.kill()
    t.join(5)
    assert rc == 130, lines
    assert not out.exists() or os.listdir(out) == []


def test_내보내는_중_CtrlC_는_끝날_때까지_기다린다(capsys):
    calls = {"n": 0}

    def fake_wait():
        calls["n"] += 1
        if calls["n"] <= 2:
            raise KeyboardInterrupt
        return {"status": "done", "result": {"folder": "x"}}

    view = B._wait_export(None, "j1", wait=fake_wait)
    assert view == {"status": "done", "result": {"folder": "x"}}
    assert calls["n"] == 3
    out = capsys.readouterr().out
    assert out.count(B.TEXT["export_wait"]) == 1
    # 명령줄이 미뤄 센 SIGINT(interrupted)로도 한 번만 적음
    state = {"n": 0}
    seq = iter([{"status": "running"}, {"status": "running"}, {"status": "done"}])

    def counted_wait():
        state["n"] += 1
        return next(seq)

    assert B._wait_export(None, "j2", wait=counted_wait, interrupted=state)["status"] == "done"
    assert capsys.readouterr().out.count(B.TEXT["export_wait"]) == 1


def test_내보내기에서_원본이_바뀐_사진만_뺀다(tmp_path):
    from plantimg.api import read_image, write_image
    info, gate, out, proc, lines, t = _gated(tmp_path, n=4)
    try:
        _release_until(gate, 4, lines)
        first = os.path.join(info["folder"], info["photos"][0])
        rgb = read_image(first)
        rgb[0, 0] = 255 - rgb[0, 0]
        write_image(first, rgb)
        (gate / "go_all").touch()
        rc = proc.wait(timeout=120)
    finally:
        if proc.poll() is None:
            proc.kill()
    t.join(5)
    assert rc == 1, lines
    folder = S.only_folder(out)
    rows, _ = S.read_csv_rows(os.path.join(folder, "실패_목록.csv"))
    assert [(r[0], r[2]) for r in rows[1:]] == [(info["photos"][0], "source_changed")]
    assert [im["name"] for im in S.read_json(folder)["images"]] == info["photos"][1:]


def test_Flask_없이_돈다(tmp_path):
    info = S.make_folder(tmp_path, n=2, extras=False)
    code = ("import sys; sys.modules['flask'] = None; import runpy; "
            "runpy.run_module('plantimg.batch', run_name='__main__', alter_sys=True)")
    rc, text = S.run_cli(["--help"], prefix=["-c", code])
    assert rc == 0, text
    rc, text = S.run_cli([info["folder"], "--recipe", "seed_shape", "--out", tmp_path / "결과"], prefix=["-c", code])
    assert rc == 0, text
    assert "flask" not in [m[0] for m in B.CLI_MODULES]
    seen = []
    missing_packages(find_spec=lambda m: seen.append(m) or object())
    assert seen == [m[0] for m in REQUIRED_MODULES] and "flask" in seen        # 인자 없이는 지금처럼 flask 도 봄


def test_기본_결과_상위_폴더(tmp_path, monkeypatch, capsys):
    info = S.make_folder(tmp_path, n=2, extras=False)
    default = tmp_path / "기본 결과"
    monkeypatch.setattr(paths, "DEFAULT_RESULTS_DIR", str(default))
    assert B.main([info["folder"], "--recipe", "seed_shape"]) == 0
    S.only_folder(default)
    assert "결과 상위 폴더: %s" % default in capsys.readouterr().out


def test_cp949_콘솔(tmp_path):
    info = S.make_folder(tmp_path, n=2)
    rc, text = S.run_cli([info["folder"], "--recipe", "seed_shape", "--out", tmp_path / "결과"],
                         env={"PYTHONIOENCODING": "cp949"})
    assert rc == 1, text
    assert "UnicodeEncodeError" not in text and "Traceback" not in text
