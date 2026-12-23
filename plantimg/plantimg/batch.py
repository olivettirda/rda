"""python -m plantimg.batch: 사진 폴더 전체를 한 레시피로 분석하고 결과 폴더 하나로 내보냅니다(docs/SPEC.md 13장,
Phase 7 설계 4장).

    python -m plantimg.batch <사진 폴더> --recipe <레시피 id·이름 또는 .json 경로> [--out <결과 상위 폴더>]
                             [--dpi <수> | --paper <가로>x<세로> | --paper off]
                             [--part-source color|draw] [--regions <영역 폴더>]
    python -m plantimg.batch --rerun <분석조건.json> [--out <결과 상위 폴더>] [--photos <사진 폴더>]

화면의 [모두 분석]과 같은 세션 함수(Session._start_batch)를 부릅니다. 그래서 두 길의 결과가 같습니다.

축척(Phase 9 갈래 S): 사진마다 화면과 같은 처음 축척(긴 변/짧은 변 비가 A4 와 1 % 안이면 'A4 용지 가정', 아니면 파일
dpi, 둘 다 없으면 축척 없음)을 씁니다. --dpi 는 모든 것보다 앞섭니다. --paper <가로>x<세로>(mm)는 모든 사진에 그 용지
축척을 쓰고(사진마다 자기 짧은 변으로 mm/px 를 셈, 비가 다르면 주의를 적음), --paper off 는 자동 용지를 끕니다
(파일 dpi → 축척 없음). --dpi 와 --paper 는 함께 쓰지 않습니다.
이 모듈은 Flask 를 불러오지 않습니다(plantimg.app.session·jobs·paths·__main__ 은 Flask 없이 들여옴, 설계 4.1).

쓰는 곳은 --out 아래 새 결과 폴더 하나뿐입니다. 원본 사진 폴더, --rerun 의 앞 결과 폴더, --regions 폴더에는 쓰지
않습니다(설계 4.5). 영역 파일과 내 레시피 파일은 임시 폴더에 복사해 쓰고 끝나면 지웁니다.

종료 코드(설계 4.6): 0 모두 분석·내보냄, 1 일부 실패, 2 파이썬·꾸러미 문제, 3 인자·레시피·json 문제,
4 결과 없음, 5 Ctrl+C 한 번(지금 사진까지 분석하고 내보냄), 6 내보내기 작업 오류, 130 Ctrl+C 두 번.
"""

import copy
import json
import os
import shutil
import signal
import sys
import tempfile
import threading
import time

from .app.__main__ import (
    MIN_PYTHON,
    REQUIRED_MODULES,
    TEXT_BAD_ARGS,
    TEXT_BAD_ARGS_DETAIL,
    TEXT_BROKEN,
    TEXT_BROKEN_ADVICE,
    TEXT_BROKEN_DETAIL,
    TEXT_MISSING,
    TEXT_MISSING_ADVICE,
    TEXT_OLD_PYTHON,
    TEXT_OLD_PYTHON_ADVICE,
    ArgumentsError,
    _Parser,
    _quiet_encoding_errors,
    broken_packages,
    install_command,
    missing_packages,
    say,
)

__all__ = [
    "CLI_MODULES",
    "REQUIRED_RERUN_KEYS",
    "PER_PHOTO_EXPORT_CODES",
    "GATE_ENV",
    "TEXT",
    "make_test_gate",
    "missing_rerun_keys",
    "main",
]

# 명령줄은 Flask 없이 돕니다(설계 4.1, C-24). 화면 앱의 꾸러미 목록에서 flask 만 뺍니다.
CLI_MODULES = tuple(m for m in REQUIRED_MODULES if m[0] != "flask")

# 내보내기 오류 가운데 사진 하나로 좁혀지는 것(설계 4.3 의 8, C-23). 그 사진만 실패 목록으로 옮기고 다시 내보냅니다.
PER_PHOTO_EXPORT_CODES = ("source_missing", "source_unreadable", "source_changed")

# 다시 돌리는 데 필요한 분석조건.json 키(설계 4.4, C-18). 'images[]' 는 사진마다 봅니다.
REQUIRED_RERUN_KEYS = {
    "common": (
        "recipe", "recipe.definition", "images",
        "images[].name", "images[].path", "images[].sha256", "images[].scale",
        "images[].settings.split", "images[].settings.fill", "images[].settings.exclude_edges",
        "images[].settings.thin_iterations", "images[].settings.thin_kernel",
        "images[].settings.min_area_px", "images[].settings.min_area_mm2",
        "images[].settings.min_area_used.source", "images[].user_excluded",
    ),
    # 한 레시피 결과: recipe.file / 섞임 결과: recipes[].file 과 images[].recipe.id
    "single": ("recipe.file",),
    "mixed": ("recipes", "images[].recipe.id"),
    "auto_threshold": ("images[].conditions.segmentation.arguments",),
    "samples": ("images[].samples",),
    "embryo": ("images[].parts.source",),
}

# 시험 관문(설계 4.6, C-15): 이 환경 변수에 폴더가 있으면 k번째 사진을 분석하기 직전에 at_<k> 를 만들고
# go_<k> 또는 go_all 이 생길 때까지 기다립니다(60초가 지나면 그냥 지나감).
GATE_ENV = "PLANTIMG_BATCH_TEST_GATE"
GATE_TIMEOUT = 60.0
GATE_POLL = 0.05

WAIT_STEP = 0.5            # 주 스레드가 일괄을 기다리는 한 번(초). Ctrl+C 를 바로 받기 위함입니다
DPI_SOURCE_TEXT = "명령줄 --dpi"
PAPER_SOURCE_SUFFIX = "명령줄 --paper"      # --paper 로 정한 축척의 출처 글 끝('용지 가정(…) · 명령줄 --paper')
PAPER_OFF = "off"
REGIONS_IN_SOURCE = ("same", "out_under_source", "out_made_in_source")

# 콘솔 글(설계 4.2·4.4·4.6·4.7). 존댓말, 느낌표 없음.
TEXT = {
    "bad_args_advice": "python -m plantimg.batch --help 로 쓰는 법을 보십시오.",
    "need_folder": "사진 폴더나 --rerun 가운데 하나를 주십시오.",
    "need_recipe": "--recipe 로 레시피를 주십시오.",
    "rerun_mixed": "--rerun 은 사진 폴더·--recipe·--dpi·--part-source·--regions 와 함께 쓰지 않습니다.",
    # --paper(Phase 9 갈래 S)는 위 글을 바꾸지 않고 따로 알립니다(--rerun 은 앞 결과의 축척을 그대로 되살림)
    "rerun_paper": "--rerun 은 --paper 와 함께 쓰지 않습니다. 앞 결과의 축척을 그대로 씁니다.",
    "dpi_and_paper": "--dpi 와 --paper 는 함께 쓰지 않습니다. 둘 가운데 하나만 주십시오.",
    "bad_paper": "--paper 는 '<가로>x<세로>'(mm, 예: 210x297, 한 변 %d~%d) 또는 off 여야 합니다. 받은 값: %s",
    "photos_without_rerun": "--photos 는 --rerun 과만 씁니다.",
    "bad_dpi": "--dpi 는 0보다 큰 수여야 합니다. 받은 값: %s",
    "no_folder": "사진 폴더를 찾지 못했습니다: %s",
    "no_folder_advice": "폴더 경로가 맞는지 확인해 주십시오.",
    "unknown_recipe": "레시피 '%s'를 찾지 못했습니다.",
    "unknown_recipe_advice": "쓸 수 있는 레시피: %s 또는 내 레시피 .json 파일 경로를 주십시오.",
    "bad_recipe_file": "레시피 파일을 읽지 못했습니다: %s",
    "bad_recipe_file_advice": "화면에서 [내 레시피로 저장]한 .json 파일을 주십시오.",
    "needs_samples": "'%s' 레시피는 표본색이 있어야 분석할 수 있습니다.",
    "needs_samples_advice": "화면에서 표본색을 찍고 [내 레시피로 저장]한 뒤 그 .json 파일을 --recipe 로 주십시오.",
    "part_source_only": "--part-source 는 배 레시피에서만 씁니다.",
    "part_source_only_advice": "--part-source 를 빼거나 배 레시피를 주십시오.",
    "out_in_prev": "결과 상위 폴더가 앞 결과 폴더 안에 있습니다.",
    "out_in_prev_advice": "앞 결과 폴더 밖의 폴더를 --out 으로 주십시오.",
    "rerun_unreadable": "분석조건.json 을 읽지 못했습니다: %s",
    "rerun_unreadable_advice": "결과 폴더의 분석조건.json 경로를 주십시오.",
    "rerun_missing_key": "분석조건.json 에 다시 돌리는 데 필요한 값이 없습니다: %s",
    "rerun_missing_key_advice": "이 판의 프로그램으로 내보낸 결과의 분석조건.json 을 주십시오.",
    "rerun_recipe": "분석조건.json 의 레시피 '%s'를 다시 만들 수 없습니다.",
    "rerun_recipe_advice": "그 레시피를 .json 파일로 저장해 --recipe 로 주십시오.",
    "version_differs": "이 결과는 판 %s 에서 만들었고 지금은 판 %s 입니다. 값이 다를 수 있습니다.",
    "not_found": ("사진을 찾지 못했습니다.", "--photos 로 사진이 든 폴더를 주십시오."),
    "sha_mismatch": ("사진 파일이 앞 결과의 파일과 다릅니다(SHA-256 이 다름).",
                     "같은 원본 파일을 찾아 --photos 로 그 폴더를 주십시오."),
    "no_scale_mixed": ("파일에 해상도가 없어 다른 사진과 단위(mm)가 맞지 않습니다.",
                       "--dpi 로 해상도를 주거나 이 사진을 다른 폴더로 옮겨 주십시오."),
    "photo_warning": "주의 · %s · %s",            # 사진 이름 · 글(--paper 를 적용하지 못함, 비가 다름)
    "photo_notice": "알림 · %s · %s",             # 사진 이름 · 글(용지 축척과 EXIF dpi 가 다름. 재수정 V1-01)
    "head_folder": "사진 폴더: %s",
    "head_rerun": "다시 돌릴 분석조건: %s",
    "head_recipe": "레시피: %s(%s)",
    "head_out": "결과 상위 폴더: %s",
    "head_count": "사진 %d장을 차례로 분석합니다.",
    "skipped": "열지 않음 · %s · %s",
    "line_done": "%s %s  분석함 · 물체 %d개 · %s",
    "line_failed": "%s %s  실패 · %s",
    "warning": "주의 · %s",
    "stop": "멈추기를 받았습니다. 지금 사진까지 분석하고 멈춥니다. 바로 끝내려면 Ctrl+C 를 한 번 더 누르십시오.",
    "export_wait": "내보내는 중입니다. 결과 폴더가 반쯤 남지 않게 내보내기를 마친 뒤 끝냅니다.",
    "unit_left_out": "단위가 맞지 않아 뺀 사진 %d장",
    "not_done": "남은 사진 %d장은 분석하지 않았습니다.",
    "not_done_name": "분석하지 않음 · %s",
    "summary": "분석 %d장, 실패 %d장, 걸린 시간 %s",
    "result_folder": "결과 폴더: %s",
    "failure_list": "실패 목록: %s",
    "no_photos": "분석할 사진이 없습니다.",
    "no_photos_advice": "사진(jpg·png·tif·bmp)이 든 폴더를 주십시오.",
    "export_failed": "내보내지 못했습니다: %s",
    "batch_error": "일괄 처리가 뜻밖의 오류로 멈췄습니다: %s",
}


# -- 작은 도움 함수 ---------------------------------------------------------------

def make_test_gate(folder, timeout=GATE_TIMEOUT, poll=GATE_POLL):
    """시험 관문 함수(설계 4.6, C-15). gate(k): k번째(1부터) 사진을 분석하기 직전에 <folder>/at_<k> 를 만들고
    <folder>/go_<k> 또는 <folder>/go_all 이 생길 때까지 poll 초마다 봅니다. timeout 초가 지나면 그냥 지나갑니다."""
    folder = os.path.abspath(folder)

    def gate(k):
        try:
            os.makedirs(folder, exist_ok=True)
            with open(os.path.join(folder, "at_%d" % k), "w", encoding="utf-8"):
                pass
        except OSError:
            return
        go_k, go_all = os.path.join(folder, "go_%d" % k), os.path.join(folder, "go_all")
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            if os.path.exists(go_k) or os.path.exists(go_all):
                return
            time.sleep(poll)

    return gate


def _elapsed_text(seconds):
    """걸린 시간 글(설계 4.7): 60초 미만은 'N초', 그 이상은 'N분 N초'."""
    s = int(round(seconds))
    if s < 60:
        return "%d초" % s
    return "%d분 %d초" % (s // 60, s % 60)


def _say_pair(message, advice=None):
    say(message)
    if advice:
        say(advice)


class _Stop(Exception):
    """시작하지 않고 끝냄(종료 코드와 글 두 줄)."""

    def __init__(self, code, message="", advice=""):
        super().__init__(message)
        self.code = code
        self.message = message
        self.advice = advice


def _builtin_recipes():
    """기본 레시피 일곱 [(id, dict)](화면 목록 순서: 기본 다섯 → 부분 영역 둘). Phase 11 에 '종자 형태(표본색)'가 더해져
    여섯에서 일곱이 되었습니다(결정 P11-C)."""
    from .app import engine
    out = []
    names = engine.list_recipes()
    for rid in engine.BUILTIN_ORDER:
        if rid in names:
            out.append((rid, engine.load_recipe(rid)))
    for rid in engine.PART_RECIPE_ORDER:
        out.append((rid, engine.load_part_recipe(rid)))
    return out


def _recipe_list_text(builtins):
    return ", ".join("%s(%s)" % (rid, r.get("name", "")) for rid, r in builtins)


def _parse(argv):
    parser = _Parser(prog="python -m plantimg.batch",
                     description="사진 폴더 전체를 한 레시피로 분석하고 결과 폴더 하나로 내보냅니다.")
    parser.add_argument("folder", nargs="?", default=None, help="분석할 사진이 든 폴더(하위 폴더는 보지 않음)")
    parser.add_argument("--recipe", default=None, help="레시피 id, 레시피 이름 또는 내 레시피 .json 파일 경로")
    parser.add_argument("--out", default=None, help="결과 폴더를 만들 상위 폴더(기본: 저장소의 results)")
    parser.add_argument("--dpi", default=None, help="모든 사진의 해상도(dpi). 다른 축척보다 앞섭니다")
    parser.add_argument("--paper", default=None,
                        help="모든 사진에 쓸 용지 크기 '<가로>x<세로>'(mm, 예: 210x297). 사진마다 짧은 변끼리 맞춰 "
                             "mm/px 를 셉니다. off 면 A4 자동 가정을 끕니다(파일 dpi → 축척 없음). 주지 않으면 사진의 "
                             "가로세로 비가 A4 와 1 %% 안일 때 A4 를 가정합니다")
    parser.add_argument("--part-source", default=None, choices=("color", "draw"), help="배 재는 법(배 레시피)")
    parser.add_argument("--regions", default=None, help="직접 그린 영역 파일 폴더(읽기만 함)")
    parser.add_argument("--rerun", default=None, help="앞 결과의 분석조건.json")
    parser.add_argument("--photos", default=None, help="다시 돌릴 때 사진을 찾을 폴더")
    return parser.parse_args(argv)


def _check_args(args):
    """인자 조합과 값(설계 4.2). 맞지 않으면 _Stop(3)."""
    if args.rerun is not None:
        if any(v is not None for v in (args.folder, args.recipe, args.dpi, args.part_source, args.regions)):
            raise _Stop(3, TEXT["rerun_mixed"], TEXT["bad_args_advice"])
        if args.paper is not None:
            raise _Stop(3, TEXT["rerun_paper"], TEXT["bad_args_advice"])
        return
    if args.photos is not None:
        raise _Stop(3, TEXT["photos_without_rerun"], TEXT["bad_args_advice"])
    if args.folder is None:
        raise _Stop(3, TEXT["need_folder"], TEXT["bad_args_advice"])
    if args.recipe is None:
        raise _Stop(3, TEXT["need_recipe"], TEXT["bad_args_advice"])
    if args.dpi is not None:
        try:
            dpi = float(args.dpi)
        except ValueError:
            dpi = None
        if dpi is None or not dpi > 0 or dpi != dpi or dpi == float("inf"):
            raise _Stop(3, TEXT["bad_dpi"] % args.dpi, TEXT["bad_args_advice"])
        args.dpi = int(dpi) if dpi == int(dpi) else dpi
    if args.paper is not None:
        if args.dpi is not None:
            raise _Stop(3, TEXT["dpi_and_paper"], TEXT["bad_args_advice"])
        args.paper = _parse_paper(args.paper)
    if not os.path.isdir(args.folder):
        raise _Stop(3, TEXT["no_folder"] % args.folder, TEXT["no_folder_advice"])


def _parse_paper(text):
    """--paper 의 값 → 'off' 또는 [가로, 세로](mm, float). 맞지 않으면 _Stop(3). 범위는 화면과 같은
    session.PAPER_MM_MIN~PAPER_MM_MAX 입니다(가로·세로 순서는 따지지 않음: 짧은 변끼리 맞춤)."""
    import math

    from .app.session import PAPER_MM_MAX, PAPER_MM_MIN
    value = str(text).strip()
    if value.lower() == PAPER_OFF:
        return PAPER_OFF
    pieces = value.lower().replace("×", "x").replace("*", "x").split("x")
    try:
        if len(pieces) != 2:
            raise ValueError(value)
        paper = [float(v) for v in pieces]
    except ValueError:
        paper = None
    if paper is None or not all(math.isfinite(v) and PAPER_MM_MIN <= v <= PAPER_MM_MAX for v in paper):
        raise _Stop(3, TEXT["bad_paper"] % (PAPER_MM_MIN, PAPER_MM_MAX, text), TEXT["bad_args_advice"])
    return paper


def _resolve_recipe(arg, builtins):
    """--recipe 의 값 → ('file', 경로) 또는 ('id', 기본 레시피 id)(설계 4.2: 파일 → id → 이름)."""
    if arg.lower().endswith(".json") and os.path.isfile(arg):
        return "file", os.path.abspath(arg)
    ids = [rid for rid, _r in builtins]
    if arg in ids:
        return "id", arg
    for rid, r in builtins:
        if r.get("name") == arg:
            return "id", rid
    raise _Stop(3, TEXT["unknown_recipe"] % arg, TEXT["unknown_recipe_advice"] % _recipe_list_text(builtins))


def _check_out(out, folders):
    """결과 상위 폴더가 사진 폴더 안이면 _Stop(3)(내보내기와 같은 판정·글)."""
    from . import export
    for folder in folders:
        relation = export.source_out_relation(folder, out)
        if relation in export.OUT_IN_SOURCE_TEXT:
            raise _Stop(3, export.OUT_IN_SOURCE_TEXT[relation], export.OUT_IN_SOURCE_ADVICE)


def _copy_regions(original, folders):
    """영역 파일 폴더를 임시 폴더로 복사합니다(설계 4.5). 원래 폴더가 사진 폴더와 같거나 그 안이면(in_source) 화면처럼
    영역 없이 돌리므로 None 과 그 글을 돌려줍니다. 돌려주는 값: (임시 폴더 또는 None, 알릴 글 또는 None)."""
    from .app import engine
    from .app import regions as region_files
    original = os.path.abspath(original)
    for folder in folders:
        if engine.source_out_relation(folder, original) in REGIONS_IN_SOURCE:
            return None, region_files.region_message("in_source")
    temp = tempfile.mkdtemp(prefix="plantimg_regions_")
    try:
        names = sorted(os.listdir(original))
    except OSError:
        names = []
    for name in names:
        src = os.path.join(original, name)
        if name.lower().endswith(".json") and os.path.isfile(src):
            shutil.copy2(src, os.path.join(temp, name))
    return temp, None


def _remove_dirs(dirs):
    for d in dirs:
        if d:
            shutil.rmtree(d, ignore_errors=True)


def _wait_export(session, job_id, wait=None, interrupted=None):
    """내보내기 작업이 끝날 때까지 기다립니다(설계 4.6, C-15). 이 사이의 Ctrl+C 는 내보내기를 끊지 않고, 처음 한 번만
    안내 글을 적습니다. wait 는 시험용(인자 없는 함수, 작업 보기 dict 를 돌려줌). interrupted 는 Ctrl+C 를 센 dict
    ({'n': 수})이고, 이 함수가 기다리는 동안 늘면 안내 글을 적습니다(명령줄이 내보내는 동안 SIGINT 를 미뤄 셈)."""
    if wait is None:
        def wait():
            return session.jobs.wait(job_id, timeout=WAIT_STEP)
    told = False
    seen = interrupted["n"] if interrupted is not None else 0
    while True:
        try:
            if interrupted is not None and interrupted["n"] > seen and not told:
                told = True
                say(TEXT["export_wait"])
            view = wait()
            if view is None or view.get("status") not in ("queued", "running"):
                return view
        except KeyboardInterrupt:
            if not told:
                told = True
                try:
                    say(TEXT["export_wait"])
                except KeyboardInterrupt:
                    pass


class _Run:
    """한 번 돌리기의 상태: 세션, 임시 폴더, 실패 목록, 콘솔 줄 번호."""

    def __init__(self):
        self.session = None
        self.temp_dirs = []
        self.pre_failed = []          # 일괄 전에 실패한 사진(--rerun 의 not_found·sha_mismatch)
        self.order = {}               # 실패 목록 순서: 사진 열쇠 → 차례
        self.total = 0
        self.width = 1
        self.line_no = 0
        self.warned = False
        self.started = time.monotonic()
        self.recipe_name = ""
        self.printed = 0              # 지금 일괄에서 콘솔에 적은 사진 수

    def number(self):
        self.line_no += 1
        return "[%*d/%d]" % (self.width, self.line_no, self.total)

    def set_total(self, total):
        self.total = total
        self.width = len(str(total))

    def failure(self, key, name, folder, code, reason, advice):
        return {"order": self.order.get(key, len(self.order)), "name": name, "folder": folder, "code": code,
                "reason": reason, "advice": advice}


def _rows(failures):
    """실패 목록 행(사진 목록 순서)."""
    return [{k: f[k] for k in ("name", "folder", "code", "reason", "advice")}
            for f in sorted(failures, key=lambda f: f["order"])]


# -- 일괄 돌리기와 콘솔 줄(설계 4.3 의 5·6, 4.7) ------------------------------------

def _print_progress(run, b):
    s = run.session
    with s.lock:
        new = list(b.done_order[run.printed:])
        run.printed = len(b.done_order)
        failed = {f["id"]: f for f in b.failed}
        skipped = {f["id"]: f for f in b.skipped}
        info = {iid: dict(b.photo_info[iid]) for iid in new if iid in b.photo_info}
        warnings = list(b.warnings)
        names = {iid: s.images[iid].name for iid in new if iid in s.images}
    if warnings and not run.warned:
        run.warned = True
        say(TEXT["warning"] % warnings[0])
    for iid in new:
        name = names.get(iid) or (failed.get(iid) or skipped.get(iid) or {}).get("name", "")
        if iid in failed:
            say(TEXT["line_failed"] % (run.number(), name, failed[iid].get("message", "")))
        elif iid in info:
            say(TEXT["line_done"] % (run.number(), name, info[iid].get("n_rows") or 0,
                                     "%.1f초" % info[iid].get("seconds", 0.0)))
        elif iid in skipped:
            say(TEXT["line_failed"] % (run.number(), name, skipped[iid].get("reason", "")))


def _run_batch(run, templates_by_id, ids):
    """일괄을 시작하고 끝날 때까지 콘솔에 한 장 한 줄을 적습니다. 돌려주는 값: (_Batch, Ctrl+C 를 받았는지).
    분석하는 동안 Ctrl+C 한 번이면 멈추기를 요청하고(지금 사진까지 분석), 두 번째면 KeyboardInterrupt 를 그대로
    올립니다(main 이 세션을 닫고 130)."""
    s = run.session
    gate_folder = os.environ.get(GATE_ENV, "")
    gate = make_test_gate(gate_folder) if gate_folder else None
    start = s._start_batch(templates_by_id, ids, before_photo=gate)
    bid = start["batch_id"]
    b = s.batches[bid]
    interrupts = 0
    while True:
        try:
            view = s.wait_batch(bid, timeout=WAIT_STEP)
            _print_progress(run, b)
            if view["status"] != "running":
                if view["status"] == "error":
                    say(TEXT["batch_error"] % ((view.get("error") or {}).get("message", "")))
                return b, interrupts > 0
        except KeyboardInterrupt:
            interrupts += 1
            if interrupts > 1:
                raise
            s.stop_batch({"batch_id": bid})
            say(TEXT["stop"])


def _batch_failures(run, b):
    s = run.session
    out = []
    with s.lock:
        for f in b.failed:
            img = s.images.get(f["id"])
            out.append(run.failure(f["id"], f.get("name") or (img.name if img else ""), img.folder if img else "",
                                   f.get("code", ""), f.get("message", ""), f.get("advice", "")))
    return out


def _unit_mixed(run, analyzed_ids):
    """분석 뒤 단위 섞임 막기(설계 4.3 의 7, C-05): mm 사진과 px 사진이 섞이면 px 사진을 실패로 옮깁니다.
    돌려주는 값: (남은 사진 번호, 옮긴 실패 목록)."""
    s = run.session
    message, advice = TEXT["no_scale_mixed"]
    with s.lock:
        mm = {iid: s.images[iid].scale.get("mm_per_px") for iid in analyzed_ids}
        if not any(v is not None for v in mm.values()) or all(v is not None for v in mm.values()):
            return list(analyzed_ids), []
        moved = []
        for iid in analyzed_ids:
            if mm[iid] is None:
                img = s.images[iid]
                img.batch_failed = {"batch_id": None, "code": "no_scale_mixed", "message": message, "advice": advice}
                moved.append(run.failure(iid, img.name, img.folder, "no_scale_mixed", message, advice))
        return [iid for iid in analyzed_ids if mm[iid] is not None], moved


def _failure_only(run, out, failures, stopped, not_done_rows=()):
    """분석한 사진이 0장일 때(설계 4.3 의 9): 실패가 있으면 실패_목록.csv 만 든 폴더를 만듭니다.
    이때는 분석조건.json 이 없으므로, 멈춰서 분석하지 않은 사진은 콘솔에 이름을 한 장 한 줄로 적습니다(검증 재수정 RV-1)."""
    from . import export
    code = 5 if stopped else 4
    if not_done_rows:
        say(TEXT["not_done"] % len(not_done_rows))
        for row in not_done_rows:
            say(TEXT["not_done_name"] % row["name"])
    say(TEXT["summary"] % (0, len(failures), _elapsed_text(time.monotonic() - run.started)))
    if not failures:
        return code
    folder, _name = export.make_export_folder(out, run.recipe_name)
    path = os.path.join(folder, export.FAILURE_CSV_FILE)
    export.write_failure_csv(path, _rows(failures))
    say(TEXT["result_folder"] % folder)
    say(TEXT["failure_list"] % path)
    return code


def _export_and_finish(run, out, analyzed_ids, failures, stopped, not_done, record_base, definition=None):
    """단위 섞임을 고르고 내보낸 뒤 요약을 적고 종료 코드를 돌려줍니다(설계 4.3 의 7~9, 4.6)."""
    from .app.session import SessionError
    s = run.session
    ids, moved = _unit_mixed(run, analyzed_ids)
    failures = list(failures) + moved
    # 멈춰서 분석하지 않은 사진의 이름과 폴더(검증 재수정 N4). 장수만 콘솔에 적던 것을 분석조건.json 의 batch 에도 남깁니다
    with s.lock:
        not_done_rows = [{"name": d.get("name") or (s.images[d["id"]].name if d.get("id") in s.images else ""),
                          "folder": s.images[d["id"]].folder if d.get("id") in s.images else ""}
                         for d in not_done]
    if not ids:
        if moved:
            say(TEXT["unit_left_out"] % len(moved))
        return _failure_only(run, out, failures, stopped, not_done_rows)
    counter = {"n": 0}
    previous = None
    if threading.current_thread() is threading.main_thread():
        def _defer(_signum, _frame):
            counter["n"] += 1
        previous = signal.signal(signal.SIGINT, _defer)
    try:
        while True:
            record = dict(record_base, total=run.total, analyzed=len(ids), failed=_rows(failures),
                          stopped=bool(stopped), not_done=not_done_rows)
            try:
                req = s.request_export(image_ids=list(ids), definition=definition, batch_record=record)
            except SessionError as e:
                say(TEXT["export_failed"] % e.code)
                _say_pair(e.message, e.advice)
                return 6
            view = _wait_export(s, req["job_id"], interrupted=counter)
            if view is not None and view.get("status") == "done":
                result = view.get("result") or {}
                break
            err = (view or {}).get("error") or {}
            names = err.get("names") or []
            if err.get("code") in PER_PHOTO_EXPORT_CODES and names:
                with s.lock:
                    drop = [iid for iid in ids if s.images[iid].name in names]
                    for iid in drop:
                        img = s.images[iid]
                        failures.append(run.failure(iid, img.name, img.folder, err.get("code", ""),
                                                    err.get("message", ""), err.get("advice", "")))
                if drop:
                    ids = [iid for iid in ids if iid not in drop]
                    if not ids:
                        if moved:
                            say(TEXT["unit_left_out"] % len(moved))
                        return _failure_only(run, out, failures, stopped, not_done_rows)
                    continue
            say(TEXT["export_failed"] % err.get("code", ""))
            _say_pair(err.get("message", ""), err.get("advice", ""))
            return 6
    finally:
        if previous is not None:
            signal.signal(signal.SIGINT, previous)
    from . import export
    if moved:
        say(TEXT["unit_left_out"] % len(moved))
    if not_done:
        say(TEXT["not_done"] % len(not_done))
    say(TEXT["summary"] % (len(ids), len(failures), _elapsed_text(time.monotonic() - run.started)))
    folder = result.get("folder", "")
    say(TEXT["result_folder"] % folder)
    say(TEXT["failure_list"] % os.path.join(folder, export.FAILURE_CSV_FILE))
    if stopped:
        return 5
    return 1 if failures else 0


# -- 폴더 모드(설계 4.3) ----------------------------------------------------------

def _say_skipped(items):
    for item in items or []:
        say(TEXT["skipped"] % (item.get("name", ""), item.get("reason", "")))


def _open_folder(s, folder, stop_code_empty=4):
    from .app.session import SessionError
    try:
        opened = s.open_paths(paths=[folder])
    except SessionError as e:
        if e.code in ("no_images", "not_image"):
            # 열지 않은 것(하위 폴더·사진이 아닌 파일)의 까닭을 먼저 적습니다(검증 재수정 N3). 사진이 있는 폴더와 같은 줄입니다
            # 준 폴더 자신의 줄('이 폴더에서 사진을 찾지 못했습니다')은 바로 아래 글과 뜻이 같아 적지 않습니다
            me = os.path.normcase(os.path.abspath(folder))
            _say_skipped([item for item in e.extra.get("skipped") or []
                          if os.path.normcase(os.path.abspath(item.get("path") or "")) != me])
            raise _Stop(stop_code_empty, TEXT["no_photos"], TEXT["no_photos_advice"]) from None
        raise _Stop(3, e.message, e.advice) from None
    return opened


def _folder_mode(args, run):
    from .app import engine, paths
    from .app.jobs import JobQueue
    from .app.session import USER_RECIPE_PREFIX, Session, SessionError, _parts_of
    builtins = _builtin_recipes()
    kind, value = _resolve_recipe(args.recipe, builtins)
    folder = os.path.abspath(args.folder)
    out = os.path.abspath(args.out or paths.DEFAULT_RESULTS_DIR)
    _check_out(out, [folder])
    my_dir = None
    if kind == "file":
        try:
            recipe = engine.load_recipe(value)
        except engine.RecipeError as e:
            raise _Stop(3, TEXT["bad_recipe_file"] % e, TEXT["bad_recipe_file_advice"]) from None
        # 화면이 내 레시피를 읽는 길과 같은 길(C-07): 임시 내 레시피 폴더에 같은 이름으로 복사합니다
        my_dir = tempfile.mkdtemp(prefix="plantimg_recipes_")
        run.temp_dirs.append(my_dir)
        base = os.path.basename(value)
        shutil.copy2(value, os.path.join(my_dir, base))
        rid = USER_RECIPE_PREFIX + os.path.splitext(base)[0]
    else:
        rid = value
        recipe = dict(builtins)[rid]
    parts = _parts_of(recipe)
    if args.part_source is not None and (parts is None or parts.get("kind") != "embryo"):
        raise _Stop(3, TEXT["part_source_only"], TEXT["part_source_only_advice"])
    regions_dir, note = None, None
    if parts is not None:
        regions_dir, note = _copy_regions(args.regions or paths.DEFAULT_REGIONS_DIR, [folder])
        if regions_dir:
            run.temp_dirs.append(regions_dir)
    s = Session(recipe=None, results_dir=out, jobs=JobQueue(), app_info=None, my_recipes_dir=my_dir,
                part_recipes=True, regions_dir=regions_dir)
    run.session = s
    if rid not in s.recipes:
        problem = "; ".join(r.get("message", "") for r in s.recipes_skipped) or rid
        raise _Stop(3, TEXT["bad_recipe_file"] % problem, TEXT["bad_recipe_file_advice"])
    s.set_recipe({"recipe": rid})
    run.recipe_name = s.recipes[rid].get("name", rid)
    say(TEXT["head_folder"] % folder)
    say(TEXT["head_recipe"] % (run.recipe_name, rid))
    say(TEXT["head_out"] % out)
    if note:
        say(note)
    try:
        template = s.batch_template_for(rid, part_source=args.part_source)
    except SessionError as e:
        if e.code in ("samples_missing", "no_category"):
            raise _Stop(3, TEXT["needs_samples"] % run.recipe_name, TEXT["needs_samples_advice"]) from None
        raise _Stop(3, e.message, e.advice) from None
    opened = _open_folder(s, folder)
    _say_skipped(opened.get("skipped"))
    ids = list(s.images)
    if not ids:
        raise _Stop(4, TEXT["no_photos"], TEXT["no_photos_advice"])
    run.order = {iid: k for k, iid in enumerate(ids)}
    if args.dpi is not None:
        for iid in ids:
            try:
                res = s.set_scale(iid, {"method": "dpi", "dpi": args.dpi, "base_version": s.images[iid].version})
            except SessionError:
                continue                      # 읽지 못하는 파일 등. 분석에서 그 까닭으로 실패합니다
            s._restore_scale(iid, dict(res["scale"], source=DPI_SOURCE_TEXT))
    elif args.paper is not None:
        _apply_paper(s, ids, args.paper)
    else:
        _say_paper_warnings(s, ids)           # 처음 축척이 'A4 용지 가정'인 사진의 주의(파일 dpi 와 다름 등)
    run.set_total(len(ids))
    say(TEXT["head_count"] % len(ids))
    b, _interrupted = _run_batch(run, {iid: template for iid in ids}, ids)
    with s.lock:
        analyzed = list(b.analyzed)
        not_done = list(b.not_done)
        stopped = bool(b.stopped)
    record_base = {"mode": "folder", "source": folder, "recipe_arg": args.recipe, "dpi": args.dpi,
                   **({"paper": args.paper} if args.paper is not None else {}),
                   "part_source": args.part_source, "rerun_of": None}
    return _export_and_finish(run, out, analyzed, _batch_failures(run, b), stopped, not_done, record_base)


def _apply_paper(s, ids, paper):
    """--paper 를 사진마다 적용합니다(Phase 9 갈래 S 설계 6). 'off' 이면 자동 A4 가정을 끈 처음 축척(파일 dpi → 없음)을,
    [가로, 세로] 이면 그 용지 축척(사진마다 자기 짧은 변으로 셈)을 둡니다. 용지 축척을 셀 수 없는 사진(크기를 못 읽음 등)은
    처음 축척 그대로 두고 콘솔에 한 줄 적습니다. 비가 용지와 다른 사진은 콘솔에 '주의'를 적고, 그 주의는 결과 폴더의
    분석 조건(축척 주의)에도 남습니다."""
    from .app.session import SessionError, initial_scale
    for iid in ids:
        img = s.images[iid]
        if paper == PAPER_OFF:
            s._restore_scale(iid, initial_scale(img.file_info, auto_paper=False))
            continue
        try:
            res = s.set_scale(iid, {"method": "paper", "paper_mm": list(paper), "base_version": img.version})
        except SessionError as e:
            if img.file_info is not None:          # 읽지 못하는 파일은 분석에서 그 까닭으로 실패합니다
                say(TEXT["photo_warning"] % (img.name, e.message))
            continue
        scale = dict(res["scale"], source="%s · %s" % (res["scale"]["source"], PAPER_SOURCE_SUFFIX))
        s._restore_scale(iid, scale)
    _say_paper_warnings(s, ids)


def _say_paper_warnings(s, ids):
    """축척이 용지(자동 A4 가정이거나 --paper)인 사진마다 그 '주의'(session.paper_warnings: 파일 dpi 와 1 % 넘게 다름,
    비가 용지와 1 % 넘게 다름)를 콘솔에 한 줄씩 적습니다. 화면을 보지 않는 명령줄에서도 알 수 있게 합니다. 같은 주의는
    결과 폴더의 분석 조건(json 의 scale.warnings, 시트 3 의 '축척 주의')에도 남습니다(Phase 9 갈래 S 설계 6).
    용지 축척과 EXIF dpi 가 1 % 넘게 다른 사진의 '알림'(session.paper_notices, 재수정 V1-01)은 화면과 같이 '알림' 줄로
    적습니다(분석 조건의 '축척 주의'에는 넣지 않음. EXIF 값은 축척 기록의 file.exif_dpi 에 남습니다)."""
    from .app.session import paper_notices, paper_warnings
    for iid in ids:
        img = s.images[iid]
        for w in paper_warnings(img.scale):
            say(TEXT["photo_warning"] % (img.name, w["message"]))
        for w in paper_notices(img.scale):
            say(TEXT["photo_notice"] % (img.name, w["message"]))


# -- 다시 돌리기(설계 4.4) ---------------------------------------------------------

def _get(obj, dotted):
    """점 경로의 값. 없으면 (False, None)."""
    cur = obj
    for part in dotted.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return False, None
        cur = cur[part]
    return True, cur


def _image_recipe(record, entry):
    """사진 항목의 (레시피 id, 레시피 dict). 찾지 못하면 (None, None)."""
    recipes = record.get("recipes")
    if isinstance(recipes, list):
        ok, rid = _get(entry, "recipe.id")
        if not ok:
            return None, None
        for r in recipes:
            if isinstance(r, dict) and r.get("id") == rid:
                return rid, r.get("file") if isinstance(r.get("file"), dict) else None
        return rid, None
    ok, file = _get(record, "recipe.file")
    if not ok or not isinstance(file, dict):
        return None, None
    return _file_id(file), file


def _file_id(file):
    """레시피 파일 dict 의 목록 id. id 가 없으면 생성자 레시피의 목록 id('session')입니다(세션 규칙)."""
    from .app.session import SESSION_RECIPE_ID
    rid = file.get("id")
    return rid if rid is not None else SESSION_RECIPE_ID


def _recipe_kinds(recipe):
    """레시피 dict 의 종류 묶음(REQUIRED_RERUN_KEYS 의 열쇠)."""
    from .app.session import _is_samples_recipe, _parts_of
    kinds = ["samples" if _is_samples_recipe(recipe) else "auto_threshold"]
    parts = _parts_of(recipe)
    if parts is not None and parts.get("kind") == "embryo":
        kinds.append("embryo")
    return kinds


def missing_rerun_keys(record):
    """분석조건.json(dict)에서 다시 돌리는 데 필요한데 없는 키의 점 경로 목록(예: 'images[2].scale', 설계 4.4).
    레시피 종류마다 보는 키가 다릅니다(C-18): 표본색 레시피에는 segmentation.arguments 를 요구하지 않습니다."""
    if not isinstance(record, dict):
        return ["recipe"]
    missing = []
    mixed = isinstance(record.get("recipes"), list)
    top = [k for k in REQUIRED_RERUN_KEYS["common"] if not k.startswith("images[]")]
    top += [k for k in REQUIRED_RERUN_KEYS["mixed" if mixed else "single"] if not k.startswith("images[]")]
    for key in top:
        if not _get(record, key)[0]:
            missing.append(key)
    images = record.get("images")
    if not isinstance(images, list):
        return missing + ([] if "images" in missing else ["images"])
    per_image = [k for k in REQUIRED_RERUN_KEYS["common"] if k.startswith("images[].")]
    if mixed:
        per_image += [k for k in REQUIRED_RERUN_KEYS["mixed"] if k.startswith("images[].")]
    for i, entry in enumerate(images):
        keys = list(per_image)
        _rid, recipe = _image_recipe(record, entry if isinstance(entry, dict) else {})
        if recipe is not None:
            for kind in _recipe_kinds(recipe):
                keys += list(REQUIRED_RERUN_KEYS[kind])
        for key in keys:
            sub = key[len("images[]."):]
            if not _get(entry, sub)[0]:
                missing.append("images[%d].%s" % (i, sub))
    return missing


def _json_like(value):
    from . import export
    return json.loads(json.dumps(export._json_value(value), ensure_ascii=False))


def _plan_recipes(record, builtins):
    """앞 결과의 레시피들을 원래 id 로 등록할 길을 정합니다(설계 4.4 표 '레시피 전체', C-07).
    돌려주는 값: (내 레시피 파일 {파일 이름: dict}, 생성자 레시피 dict 또는 None, 쓰는 id 목록)."""
    from .app.session import USER_RECIPE_PREFIX
    if isinstance(record.get("recipes"), list):
        entries = [(r.get("id"), r.get("file")) for r in record["recipes"] if isinstance(r, dict)]
    else:
        file = record["recipe"]["file"]
        entries = [(_file_id(file) if isinstance(file, dict) else None, file)]
    builtin = dict(builtins)
    mine, constructor, ids = {}, [], []
    for rid, file in entries:
        if not isinstance(rid, str) or not isinstance(file, dict):
            raise _Stop(3, TEXT["rerun_recipe"] % rid, TEXT["rerun_recipe_advice"])
        ids.append(rid)
        if rid in builtin and _json_like(dict(file, id=None)) == _json_like(dict(builtin[rid], id=None)):
            continue
        if rid.startswith(USER_RECIPE_PREFIX):
            mine[rid[len(USER_RECIPE_PREFIX):] + ".json"] = file
            continue
        constructor.append((rid, file))
    if len(constructor) > 1:
        raise _Stop(3, TEXT["rerun_recipe"] % constructor[1][0], TEXT["rerun_recipe_advice"])
    if not constructor:
        return mine, None, ids
    rid, file = constructor[0]
    # id 가 없던 생성자 레시피는 id 없이 넘겨 세션이 같은 'session' 으로 등록하게 합니다(파일 dict 도 같게 남음)
    return mine, (dict(file) if file.get("id") is None else dict(file, id=rid)), ids


def _find_photo(entry, photos):
    """사진 찾기(설계 4.4): json 의 경로 → --photos/<이름>. 돌려주는 값: (경로 또는 None, 실패 code 또는 None).
    두 곳을 차례로 보고 SHA-256 이 앞 결과와 같은 첫 파일을 씁니다(검증 재수정 N1: json 경로에 내용이 바뀐 파일이
    남아 있어도 --photos 에 원래 파일이 있으면 그것을 씀). 찾은 파일이 모두 다르면 처음 찾은 파일로 sha_mismatch 입니다."""
    from .app import paths
    cands = []
    path = entry.get("path")
    if isinstance(path, str) and os.path.isfile(path):
        cands.append(os.path.abspath(path))
    if photos:
        cand = os.path.abspath(os.path.join(photos, entry.get("name") or ""))
        if os.path.isfile(cand) and all(os.path.normcase(cand) != os.path.normcase(c) for c in cands):
            cands.append(cand)
    mismatch = None
    for found in cands:
        try:
            digest = paths.sha256_file(found)
        except OSError:
            continue
        if digest == entry.get("sha256"):
            return found, None
        if mismatch is None:
            mismatch = found
    if mismatch is not None:
        return mismatch, "sha_mismatch"
    return None, "not_found"


def _rerun_template(s, rid, recipe, entry):
    """사진 하나의 틀(설계 4.4 표): 레시피 기본 설정 + 앞 결과의 분리 설정·최소 면적·임계값·표본·배 재는 법."""
    from .app.session import _is_samples_recipe, _parts_of
    from .pipeline import MIN_AREA_SOURCE_USER
    samples = None
    if _is_samples_recipe(recipe):
        samples = [{"name": c["name"], "background": bool(c["background"]),
                    "points": [dict(p, image_id=None) for p in (c.get("points") or [])]}
                   for c in entry["samples"]]
    part_source = None
    parts = _parts_of(recipe)
    if parts is not None and parts.get("kind") == "embryo":
        part_source = entry["parts"]["source"]
    template = s.batch_template_for(rid, samples=samples, part_source=part_source)
    settings = template["settings"]
    st = entry["settings"]
    given = settings["given"]
    for key in ("split", "fill", "exclude_edges", "thin_iterations", "thin_kernel"):
        given[key] = st[key]
    if st["min_area_used"]["source"] == MIN_AREA_SOURCE_USER:
        given["min_area_px"] = st["min_area_px"]
        given["min_area_mm2"] = st["min_area_mm2"]
    if samples is None:
        arguments = entry["conditions"]["segmentation"]["arguments"]
        settings["method"] = arguments["method"]
        settings["value"] = arguments.get("value")
    return template


def _rerun_mode(args, run):
    from .app import engine, paths
    from .app.jobs import JobQueue
    from .app.session import Session, SessionError, _parts_of
    json_path = os.path.abspath(args.rerun)
    try:
        with open(json_path, encoding="utf-8-sig") as f:
            record = json.load(f)
    except (OSError, ValueError) as e:
        raise _Stop(3, TEXT["rerun_unreadable"] % e, TEXT["rerun_unreadable_advice"]) from None
    if not isinstance(record, dict):
        raise _Stop(3, TEXT["rerun_unreadable"] % json_path, TEXT["rerun_unreadable_advice"])
    prev = os.path.dirname(json_path)
    out = os.path.abspath(args.out or paths.DEFAULT_RESULTS_DIR)
    # --out 이 앞 결과 폴더와 같거나 그 안이면 받지 않습니다(설계 4.2, C-17)
    if engine.source_out_relation(prev, out) in REGIONS_IN_SOURCE or paths.is_inside(out, prev):
        raise _Stop(3, TEXT["out_in_prev"], TEXT["out_in_prev_advice"])
    missing = missing_rerun_keys(record)
    if missing:
        raise _Stop(3, TEXT["rerun_missing_key"] % ", ".join(missing), TEXT["rerun_missing_key_advice"])
    builtins = _builtin_recipes()
    mine, constructor, _ids = _plan_recipes(record, builtins)
    photos = os.path.abspath(args.photos) if args.photos else None
    images = record["images"]
    run.set_total(len(images))
    found = []                                  # (json 차례, 경로)
    for k, entry in enumerate(images):
        path, code = _find_photo(entry, photos)
        if code is None:
            found.append((k, path))
            continue
        message, advice = TEXT[code]
        folder = os.path.dirname(path) if path else os.path.dirname(entry.get("path") or "")
        run.pre_failed.append({"order": k, "name": entry.get("name", ""), "folder": folder, "code": code,
                               "reason": message, "advice": advice})
    folders = list(dict.fromkeys(os.path.dirname(p) for _k, p in found))
    _check_out(out, folders)
    my_dir = None
    if mine:
        my_dir = tempfile.mkdtemp(prefix="plantimg_recipes_")
        run.temp_dirs.append(my_dir)
        for name, file in mine.items():
            with open(os.path.join(my_dir, name), "w", encoding="utf-8") as f:
                json.dump(file, f, ensure_ascii=False, indent=2)
    recipes_by_image = [_image_recipe(record, entry) for entry in images]
    regions_dir, note = None, None
    if any(r is not None and _parts_of(r) is not None for _rid, r in recipes_by_image):
        regions_dir, note = _copy_regions(os.path.join(prev, "영역"), folders)
        if regions_dir:
            run.temp_dirs.append(regions_dir)
    s = Session(recipe=constructor, results_dir=out, jobs=JobQueue(), app_info=None, my_recipes_dir=my_dir,
                part_recipes=True, regions_dir=regions_dir)
    run.session = s
    for rid, _r in recipes_by_image:
        if rid not in s.recipes:
            raise _Stop(3, TEXT["rerun_recipe"] % rid, TEXT["rerun_recipe_advice"])
    run.recipe_name = (record.get("recipe") or {}).get("name") or s.recipes[recipes_by_image[0][0]].get("name", "")
    say(TEXT["head_rerun"] % json_path)
    say(TEXT["head_recipe"] % (run.recipe_name, ", ".join(dict.fromkeys(rid for rid, _r in recipes_by_image))))
    say(TEXT["head_out"] % out)
    version = (record.get("program") or {}).get("version")
    if version is not None and version != engine.VERSION:
        say(TEXT["version_differs"] % (version, engine.VERSION))
    if note:
        say(note)
    for f in run.pre_failed:
        say(TEXT["line_failed"] % (run.number(), f["name"], f["reason"]))
    ids, by_order = [], {}
    if found:
        s.set_recipe({"recipe": recipes_by_image[found[0][0]][0]})
        try:
            opened = s.open_paths(paths=[p for _k, p in found])
        except SessionError as e:
            for k, p in found:
                run.pre_failed.append({"order": k, "name": images[k].get("name", ""), "folder": os.path.dirname(p),
                                       "code": e.code, "reason": e.message, "advice": e.advice})
                say(TEXT["line_failed"] % (run.number(), images[k].get("name", ""), e.message))
            opened = {"skipped": []}
            found = []
        key_of = {os.path.normcase(os.path.abspath(p)): k for k, p in found}
        with s.lock:
            for img in s.images.values():
                k = key_of.get(os.path.normcase(os.path.abspath(img.path)))
                if k is not None and k not in by_order.values():
                    by_order[img.id] = k
        for item in opened.get("skipped") or []:
            k = key_of.get(os.path.normcase(os.path.abspath(item.get("path") or "")))
            if k is None or item.get("code") in ("already_open", "duplicate"):
                continue
            run.pre_failed.append({"order": k, "name": item.get("name", ""), "folder": os.path.dirname(item["path"]),
                                   "code": item.get("code", ""), "reason": item.get("reason", ""),
                                   "advice": item.get("advice", "")})
            say(TEXT["line_failed"] % (run.number(), item.get("name", ""), item.get("reason", "")))
        ids = sorted(by_order, key=lambda iid: by_order[iid])
    run.order = dict(by_order)
    templates = {}
    for iid in ids:
        entry = images[by_order[iid]]
        rid, recipe = recipes_by_image[by_order[iid]]
        s._restore_scale(iid, entry["scale"])
        try:
            templates[iid] = _rerun_template(s, rid, s.recipes[rid], entry)
        except SessionError as e:
            raise _Stop(3, e.message, e.advice) from None
    record_base = {"mode": "rerun", "source": photos, "recipe_arg": None, "dpi": None, "part_source": None,
                   "rerun_of": {"path": json_path, "exported_at": record.get("exported_at")}}
    if ids:
        say(TEXT["head_count"] % len(ids))
        b, _interrupted = _run_batch(run, templates, ids)
        with s.lock:
            analyzed = list(b.analyzed)
            not_done = list(b.not_done)
            stopped = bool(b.stopped)
        failures = _batch_failures(run, b)
    else:
        analyzed, not_done, stopped, failures = [], [], False, []
    # 뺀 물체(설계 4.4 표): 분석 뒤 같은 번호를 뺍니다
    for iid in analyzed:
        labels = images[by_order[iid]].get("user_excluded") or []
        if labels:
            s.edit(iid, {"action": "exclude", "labels": [int(v) for v in labels],
                         "base_version": s.images[iid].version})
    failures = list(run.pre_failed) + failures
    definition = (record.get("recipe") or {}).get("definition")
    return _export_and_finish(run, out, analyzed, failures, stopped, not_done, record_base, definition=definition)


# -- 시작 -------------------------------------------------------------------------

def main(argv=None):
    """명령줄 실행. 돌려주는 값: 종료 코드(설계 4.6)."""
    _quiet_encoding_errors()
    try:
        args = _parse(argv)
    except ArgumentsError as e:
        say(TEXT_BAD_ARGS)
        say(TEXT["bad_args_advice"])
        say(TEXT_BAD_ARGS_DETAIL % e)
        return 3
    except SystemExit as e:                     # --help(argparse 가 도움말을 적고 끝냄)
        return e.code if isinstance(e.code, int) else 0
    version = tuple(sys.version_info)[:3]
    if tuple(version[:2]) < MIN_PYTHON:
        say(TEXT_OLD_PYTHON % (MIN_PYTHON[0], MIN_PYTHON[1], ".".join(str(v) for v in version)))
        say(TEXT_OLD_PYTHON_ADVICE)
        return 2
    missing = missing_packages(modules=CLI_MODULES)
    if missing:
        say(TEXT_MISSING % ", ".join(missing))
        say(TEXT_MISSING_ADVICE)
        say(install_command())
        return 2
    broken = broken_packages(modules=CLI_MODULES)
    if broken:
        say(TEXT_BROKEN % ", ".join(b[0] for b in broken))
        say(TEXT_BROKEN_ADVICE)
        say(install_command([b[0] for b in broken]))
        for _dist, kind, text in broken:
            say(TEXT_BROKEN_DETAIL % (kind, text))
        return 2
    run = _Run()
    try:
        _check_args(args)
        code = _rerun_mode(args, run) if args.rerun is not None else _folder_mode(args, run)
    except _Stop as e:
        if e.message:
            _say_pair(e.message, e.advice)
        code = e.code
    except KeyboardInterrupt:
        code = 130                              # 분석하는 동안 Ctrl+C 두 번: 내보내지 않고 바로 끝냄
    finally:
        if run.session is not None:
            run.session.close()
        _remove_dirs(run.temp_dirs)
    return code


if __name__ == "__main__":
    sys.exit(main())
