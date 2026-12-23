"""화면 서버의 Flask 앱(docs/PHASE4_PLAN.md 5장 경로 표, 11장, 12장 보안).

create_app(...) 이 Flask 앱을 만듭니다. 띄우기(포트 고르기, 브라우저 열기)는 plantimg.app.__main__ 이 합니다.

경로(모두 JSON 은 UTF-8, 값의 무한대·NaN 은 null)
    GET  /                                     첫 화면(static/index.html 에 실행 토큰을 넣음). 쿠키를 심습니다.
    GET  /api/ping                             {'app': 'plantimg', 'name', 'version', 'run_id'} (토큰·쿠키 없이)
    GET  /api/state                            열린 사진 목록, 지금 사진, 레시피, 마지막 내보내기. Phase 5 에서
                                               'recipe_id', 'recipes'(레시피 목록), 'my_recipes_dir', 'recipes_skipped'
                                               를 더했습니다(DESIGN_P5 2.5)
    PUT  /api/recipe                           {'recipe', 'image_id'(선택), 'base_version'} → 세션 지금 레시피 바꾸기
                                               (DESIGN_P5 3.1). 그 사진을 다시 분석하면 202
    POST /api/recipes                          {'name', 'overwrite', 'image_id'(선택)} → 지금 레시피를 '내 레시피'
                                               폴더에 저장(3.7)
    POST /api/dialog                           {'kind': 'files'|'folder'} → 고른 경로(대화상자)
    POST /api/open                             {'text'} 또는 {'paths'} → {'added', 'skipped', 'images'}. 사진 요약의
                                               상태 키는 'status'('new'·'ready'·'analyzed'·'stale'·'failed')입니다
                                               (계획 5장 예시의 'state' 와 같은 것, 검증 V4-09)
    POST /api/images/<id>/load                 사진 준비 작업 → {'job_id'}
    GET  /api/images/<id>                      크기, 타일 단계, 축척과 출처, 설정, 판 번호, 읽기 알림
    GET  /api/images/<id>/tiles/<L>/<x>_<y>.jpg?v=  타일 JPEG
    PUT  /api/images/<id>/scale                축척(dpi·points·paper·none) → 축척, 분석한 뒤라면 다시 분석 작업 번호
    POST /api/images/<id>/scale/apply-folder   {'base_version'} → 같은 폴더의 열린 사진에 축척 적용(판 번호 필수)
    POST /api/images/<id>/analyze              {'method', 'value', 'settings'(보낸 키만 지금 값 위에. 까락·지경 제거
                                               'thin_iterations' 정수 0~15, 'thin_kernel' 'disk'|'rect' 포함),
                                               'reset_settings', 'base_version', 'min_area_suggestion'(true 이면
                                               지금 결과의 최소 면적 제안 값을 씀, Phase 11 P11-E)} → 분석 작업 {'job_id'}
    GET  /api/images/<id>/result?v=            열 정의, 행, 요약, 주의·알림, 뺀 물체, 기록 상태. 물체마다 번호 자리
                                               ('anchor')와 경계 상자('bbox')는 여기 rows 에 있습니다
    GET  /api/images/<id>/outlines?v=          윤곽 2진 꼴(application/octet-stream). 윤곽만 담습니다. 계획 5장 표는
                                               번호 자리·경계 상자도 여기 있다고 적었지만 /result 의 rows 에 둡니다
                                               (검증 V4-09)
    POST /api/images/<id>/recipe               {'recipe', 'base_version'} → 사진 레시피 바꾸기(3.2). 작업이면 202
    POST /api/images/<id>/samples              {'action', 'base_version', ...} → 표본색 바꾸기(3.3). 작업을 만들지
                                               않습니다('job_id' 는 늘 null)
    POST /api/images/<id>/suggest-samples      {'base_version'} → [표본 자동 찍기](Phase 11 P11-D). 고르면 레시피를
                                               '종자 형태(표본색)'로 바꾸고 점을 넣어 다시 분석(202), 못 고르면 'ok':
                                               false 와 까닭(200, 상태 그대로)
    GET  /api/images/<id>/category-overlay?analysis=<aid>  색 범주 겹쳐 보기 PNG(image/png, 3.6). 머리글
                                               X-Plantimg-Version·X-Plantimg-Analysis
    POST /api/images/<id>/regions              {'action', 'base_version', ...} → 부분 영역(배 영역 그리기·지우기, 배
                                               재는 법). 작업을 만들지 않고 값을 다시 셉니다(Phase 6 설계 4.1)
    POST /api/images/<id>/edit                 빼기·되살리기
    POST /api/images/<id>/undo, /redo          되돌리기·다시 하기
    POST /api/images/<id>/remove               사진을 목록에서 뺍니다(원본 파일은 그대로). 그 사진의 읽기·분석이 돌고
                                               있으면 409. 같은 경로를 다시 열면 분석과 뺀 물체가 되살아납니다
                                               → {'removed', 'images', 'current', 'next_id'}
    POST /api/export                           {'image_ids'(선택), 'definition'(선택: 화면이 보는 길이·폭 정의)}
                                               → 내보내기 작업 {'job_id', 'definition'}. 끝나면 export_id.
                                               'definition' 이 'SG' 이고 사진 모두에 SG 값이 있으면 QA 그림에 SG
                                               길이·폭 선을 넣습니다(Session.request_export)
    POST /api/reveal                           {'export_id'} → 서버가 만든 결과 폴더만 엽니다
    GET  /api/jobs/<id>                        작업 상태
    GET  /fonts/<파일>                          plantimg/fonts 의 OTF
    GET  /static/<파일>                         plantimg/app/static 의 파일
오류는 모두 {'error': {'code', 'message', 'advice'(, 'detail')}} 꼴입니다(필요하면 맨 위에 'state' 등을 더함).

보안(계획 12장)
- Host 가 127.0.0.1:포트 나 localhost:포트 가 아니면 403 'bad_host'(DNS 재바인딩 막기). /api/ping 도 봅니다.
- POST·PUT 등은 실행마다 바뀌는 토큰 머리글(X-Plantimg-Token)과 Origin 을 봅니다. Origin 이 있으면 이 서버의 주소여야 하고,
  없으면 Referer 가 있을 때 그 주소가 이 서버여야 합니다. Sec-Fetch-Site 가 있으면 same-origin 이어야 합니다.
  토큰은 첫 화면 HTML 안에만 있습니다.
- '/' 와 /api/ping 을 뺀 GET(타일·윤곽·글꼴·정적 파일·JSON)은 첫 화면이 심은 쿠키(SameSite=Strict, HttpOnly, 실행마다
  바뀜)나 토큰 머리글이 맞아야 합니다. 쿠키 이름에 포트를 넣어 두 프로그램이 서로의 쿠키를 덮어쓰지 않게 합니다
  (쿠키는 포트를 가리지 않습니다). 같은 PC 의 다른 포트 페이지(같은 사이트)가 <img> 로 부르면 쿠키가 함께 오므로,
  이 GET 들은 Sec-Fetch-Site 가 있으면 'same-origin' 이나 'none'(주소 칸에 직접 입력)일 때만 받습니다(검증 SEC-11).
- 결과 폴더 열기는 경로를 받지 않고 서버가 만든 결과 폴더(export_id)만 엽니다.
- 정적 파일과 첫 화면은 기억하지 않게(no-store) 보내고, 형식(MIME)은 이 파일의 MIME_TYPES 로 정합니다.
"""

import hmac
import math
import os
import secrets
import subprocess
import sys

import numpy as np
from flask import Flask, Response, request, send_from_directory
from flask.json.provider import DefaultJSONProvider
from werkzeug.exceptions import HTTPException
from werkzeug.serving import WSGIRequestHandler

from . import dialogs, engine
from .paths import DEFAULT_RESULTS_DIR
from .session import Session, SessionError
from .viewer import TileRangeError

__all__ = [
    "create_app",
    "clean_json",
    "open_folder",
    "QuietRequestHandler",
    "TOKEN_HEADER",
    "TOKEN_PLACEHOLDER",
    "TOKEN_META",
    "MIME_TYPES",
    "STATIC_DIR",
    "FONTS_DIR",
    "APP_NAME",
    "cookie_name_for",
    "BATCH_BLOCKED_ROUTES",
    "BATCH_ALLOWED_ROUTES",
]

# 모두 분석(일괄) 중의 바꾸는 요청(DESIGN_P7 2.6, C-21). 이 앱의 POST·PUT·DELETE 경로 규칙은 모두 둘 가운데 정확히
# 하나에 있어야 합니다(시험 tests/unit/test_batch_api.py 가 app.url_map 과 견줌). 새 경로를 더하면 여기에도 넣습니다.
# 막음: 일괄 중 409 batch_running(세션 메서드 맨 앞의 _check_no_batch)
BATCH_BLOCKED_ROUTES = (
    ("PUT", "/api/recipe"),
    ("POST", "/api/recipes"),
    ("PUT", "/api/images/<image_id>/scale"),
    ("POST", "/api/images/<image_id>/scale/apply-folder"),
    ("POST", "/api/images/<image_id>/analyze"),
    ("POST", "/api/images/<image_id>/samples"),
    ("POST", "/api/images/<image_id>/suggest-samples"),
    ("POST", "/api/images/<image_id>/regions"),
    ("POST", "/api/images/<image_id>/recipe"),
    ("POST", "/api/images/<image_id>/edit"),
    ("POST", "/api/images/<image_id>/undo"),
    ("POST", "/api/images/<image_id>/redo"),
    ("POST", "/api/images/<image_id>/remove"),
    ("POST", "/api/export"),
    ("POST", "/api/batch"),
)
# 받음: 사진 바꾸기(불러오기. 단 {'reload': true} 는 세션이 409, S-01)·사진 더 열기·대화상자·결과 폴더 열어 보기·멈추기
BATCH_ALLOWED_ROUTES = (
    ("POST", "/api/dialog"),
    ("POST", "/api/open"),
    ("POST", "/api/images/<image_id>/load"),
    ("POST", "/api/reveal"),
    ("POST", "/api/batch/stop"),
)

APP_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(APP_DIR, "static")
FONTS_DIR = os.path.join(os.path.dirname(APP_DIR), "fonts")
APP_NAME = "식물 영상 분석기"
TOKEN_HEADER = "X-Plantimg-Token"
# index.html 안에서 서버가 실행 토큰으로 바꾸는 글자. 화면 코드는 이 meta 의 content 를 읽어 TOKEN_HEADER 로 보냅니다.
TOKEN_PLACEHOLDER = "__PLANTIMG_TOKEN__"
TOKEN_META = '<meta name="plantimg-token" content="%s">' % TOKEN_PLACEHOLDER
# 정적 파일의 형식은 운영체제(Windows 레지스트리)에 맡기지 않고 여기서 정합니다(계획 11장).
MIME_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".mjs": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".svg": "image/svg+xml",
    ".otf": "font/otf",
    ".woff2": "font/woff2",
    ".json": "application/json",
    ".png": "image/png",
    ".txt": "text/plain; charset=utf-8",
}
FONT_EXTENSIONS = (".otf", ".woff2")
MAX_BODY_BYTES = 1 << 20

# 화면 파일이 없을 때 보내는 안내(색 값 없음). 토큰 자리는 그대로 둡니다.
FALLBACK_HTML = (
    "<!DOCTYPE html>\n<html lang=\"ko\">\n<head>\n<meta charset=\"utf-8\">\n" + TOKEN_META + "\n"
    "<title>식물 영상 분석기</title>\n</head>\n<body>\n<main>\n<h1>식물 영상 분석기</h1>\n"
    "<p>화면 파일이 없습니다.</p>\n"
    "<p>프로그램 폴더에 plantimg/app/static/index.html 이 있는지 확인해 주십시오.</p>\n"
    "</main>\n</body>\n</html>\n"
)

# 서버가 직접 내는 오류 문구(무엇 + 할 일)
ERRORS = {
    "bad_host": ("이 주소로는 열 수 없습니다.", "실행.bat이 연 주소(127.0.0.1)로 열어 주십시오."),
    "bad_origin": ("다른 웹 페이지에서 온 요청이라 받지 않았습니다.", "이 프로그램의 화면에서 다시 해 주십시오."),
    "bad_token": ("화면과 프로그램의 연결 표시가 맞지 않습니다.", "화면을 새로 고쳐 주십시오."),
    "no_cookie": ("화면을 거치지 않은 요청이라 받지 않았습니다.", "화면을 새로 고쳐 주십시오."),
    "not_found": ("요청한 주소가 없습니다.", "화면을 새로 고쳐 주십시오."),
    "method_not_allowed": ("이 주소에서는 할 수 없는 요청입니다.", "화면을 새로 고쳐 주십시오."),
    "bad_request": ("요청 내용을 읽지 못했습니다.", "화면을 새로 고쳐 주십시오."),
    "too_large": ("요청 내용이 너무 큽니다.", "경로를 나눠서 붙여 넣어 주십시오."),
    "internal": ("처리 중에 뜻밖의 오류가 났습니다.", "화면을 새로 고친 뒤 다시 해 주십시오."),
    "no_tile": ("이 타일이 없습니다.", "화면을 새로 고쳐 주십시오."),
    "bad_kind": ("모르는 대화상자 종류입니다.", "화면을 새로 고쳐 주십시오."),
    "reveal_failed": ("결과 폴더를 열지 못했습니다.", "탐색기에서 결과 폴더를 직접 열어 주십시오."),
    "export_missing": ("결과 폴더가 없습니다.", "폴더가 옮겨졌거나 지워졌는지 확인해 주십시오."),
}


def cookie_name_for(port):
    """포트마다 다른 쿠키 이름(쿠키는 포트를 가리지 않으므로 두 프로그램이 서로 덮어쓰지 않게)."""
    return "plantimg_s%d" % int(port)


def clean_json(value):
    """JSON 으로 보낼 값으로 바꿉니다: numpy 값·배열·튜플·집합을 파이썬 값으로, 무한대·NaN 은 None(null)으로."""
    if isinstance(value, dict):
        return {str(k): clean_json(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set, frozenset)):
        items = sorted(value) if isinstance(value, (set, frozenset)) else value
        return [clean_json(v) for v in items]
    if isinstance(value, np.ndarray):
        return [clean_json(v) for v in value.tolist()]
    if isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if value is None or isinstance(value, (bool, int, str)):
        return value
    return str(value)


class _JSONProvider(DefaultJSONProvider):
    sort_keys = False

    def dumps(self, obj, **kwargs):
        kwargs.setdefault("allow_nan", False)
        return super().dumps(clean_json(obj), **kwargs)


class QuietRequestHandler(WSGIRequestHandler):
    """요청마다 콘솔에 남는 기록을 끈 처리기(0.3초 폴링이 콘솔을 채우지 않게, 계획 5장)."""

    def log_request(self, code="-", size="-"):
        pass

    def log_error(self, format, *args):
        pass

    def log_message(self, format, *args):
        pass

    def log(self, type, message, *args):
        pass


def open_folder(folder):
    """탐색기(Windows)·Finder·파일 관리자로 폴더를 엽니다. 실패하면 OSError."""
    if sys.platform.startswith("win"):
        os.startfile(folder)                                   # 운영체제의 기본 동작(탐색기)으로 엽니다
    elif sys.platform == "darwin":
        subprocess.Popen(["open", folder], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    else:
        subprocess.Popen(["xdg-open", folder], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def create_app(token=None, cookie=None, port=8765, session=None, results_dir=None, static_dir=STATIC_DIR,
               fonts_dir=FONTS_DIR, reveal=None, dialog_runner=None, dialog_platform=None, run_id=None):
    """화면 서버의 Flask 앱을 만듭니다.

    매개변수
        token       : 실행 토큰(POST·PUT 머리글 X-Plantimg-Token 으로 받음). None 이면 새로 만듦.
        cookie      : 쿠키 값(GET 자원 확인용). None 이면 새로 만듦. 이름은 cookie_name_for(port).
        port        : 이 서버가 듣는 포트. Host·Origin 검사에 씁니다.
        session     : plantimg.app.session.Session(None 이면 results_dir 로 새로 만듦)
        results_dir : 결과 폴더의 상위 폴더(None 이면 저장소 뿌리의 results)
        static_dir, fonts_dir : 정적 파일·글꼴 폴더(시험용으로 바꿀 수 있음)
        reveal      : 결과 폴더를 여는 함수 reveal(folder)(None 이면 open_folder). 시험에서는 가짜를 넣습니다.
        dialog_runner, dialog_platform : plantimg.app.dialogs.open_dialog 의 runner·platform(시험용)
        run_id      : /api/ping 이 돌려줄 실행 번호(None 이면 새로 만듦)
    돌려주는 값: Flask 앱. app.config['PLANTIMG'] 에 {'token', 'cookie', 'cookie_name', 'port', 'run_id',
        'session', 'hosts', 'origins'} 가 있습니다.
    """
    token = token or secrets.token_urlsafe(32)
    cookie = cookie or secrets.token_urlsafe(32)
    run_id = run_id or secrets.token_hex(8)
    port = int(port)
    if session is None:
        session = Session(results_dir=results_dir or DEFAULT_RESULTS_DIR)
    reveal = reveal or open_folder
    cookie_name = cookie_name_for(port)
    hosts = {"127.0.0.1:%d" % port, "localhost:%d" % port}
    origins = {"http://127.0.0.1:%d" % port, "http://localhost:%d" % port}

    app = Flask("plantimg.app", static_folder=None)
    app.json = _JSONProvider(app)
    app.config["MAX_CONTENT_LENGTH"] = MAX_BODY_BYTES
    app.config["PLANTIMG"] = {"token": token, "cookie": cookie, "cookie_name": cookie_name, "port": port,
                              "run_id": run_id, "session": session, "hosts": hosts, "origins": origins}

    def error(code, status, message=None, advice=None, detail="", extra=None):
        if message is None:
            message, advice = ERRORS[code]
        body = {"error": {"code": code, "message": message, "advice": advice or ""}}
        if detail:
            body["error"]["detail"] = detail
        if extra:
            for k, v in extra.items():
                body.setdefault(k, v)
        resp = app.json.response(body)
        resp.status_code = status
        resp.headers["Cache-Control"] = "no-store"
        return resp

    def ok(body, status=200):
        resp = app.json.response(body)
        resp.status_code = status
        resp.headers["Cache-Control"] = "no-store"
        return resp

    def body_json():
        try:
            data = request.get_json(silent=True)
        except RecursionError:
            # 아주 깊게 겹친 JSON('[' 를 수만 번)은 풀다가 파이썬의 겹침 한도를 넘습니다. silent=True 는 ValueError 만
            # 받으므로 여기서 받아 '뜻밖의 오류'(500)가 아니라 읽지 못한 요청(400)으로 답합니다.
            raise SessionError("bad_request", *ERRORS["bad_request"], status=400,
                               detail="JSON 이 너무 깊게 겹쳐 있습니다.") from None
        if data is None and not request.get_data():
            return {}
        if not isinstance(data, dict):
            raise SessionError("bad_request", *ERRORS["bad_request"], status=400)
        return data

    def same(a, b):
        return isinstance(a, str) and hmac.compare_digest(a.encode("utf-8"), b.encode("utf-8"))

    # -- 보안 검사 ------------------------------------------------------------

    @app.before_request
    def guard():
        host = (request.headers.get("Host") or "").strip().lower()
        if host not in hosts:
            return error("bad_host", 403)
        if request.method in ("GET", "HEAD", "OPTIONS"):
            if request.method == "OPTIONS":
                return error("method_not_allowed", 405)
            if request.path in ("/", "/api/ping"):
                return None
            fetch_site = request.headers.get("Sec-Fetch-Site")
            if fetch_site is not None and fetch_site.strip().lower() not in ("same-origin", "none"):
                return error("bad_origin", 403)
            if same(request.cookies.get(cookie_name), cookie) or same(request.headers.get(TOKEN_HEADER), token):
                return None
            return error("no_cookie", 403)
        site = request.headers.get("Sec-Fetch-Site")
        if site is not None and site.lower() != "same-origin":
            return error("bad_origin", 403)
        origin = request.headers.get("Origin")
        if origin is not None:
            if origin.strip().lower().rstrip("/") not in origins:
                return error("bad_origin", 403)
        else:
            referer = request.headers.get("Referer")
            if referer is not None and not any(referer.lower().startswith(o + "/") for o in origins):
                return error("bad_origin", 403)
        if not same(request.headers.get(TOKEN_HEADER), token):
            return error("bad_token", 403)
        return None

    @app.after_request
    def headers(resp):
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("X-Frame-Options", "DENY")
        resp.headers.setdefault("Cache-Control", "no-store")
        return resp

    # -- 오류 꼴 --------------------------------------------------------------

    @app.errorhandler(SessionError)
    def on_session_error(e):
        return error(e.code, e.status, e.message, e.advice, detail=e.detail, extra=e.extra)

    @app.errorhandler(TileRangeError)
    def on_tile_error(e):
        return error("no_tile", 404, detail=str(e))

    @app.errorhandler(HTTPException)
    def on_http_error(e):
        code = {404: "not_found", 405: "method_not_allowed", 413: "too_large"}.get(e.code, "bad_request")
        return error(code, e.code or 400)

    @app.errorhandler(Exception)
    def on_error(e):
        return error("internal", 500, detail="%s: %s" % (type(e).__name__, e))

    # -- 첫 화면과 정적 파일 ------------------------------------------------------

    def no_store(resp):
        resp.headers["Cache-Control"] = "no-store"
        return resp

    @app.route("/")
    def index():
        path = os.path.join(static_dir, "index.html")
        try:
            with open(path, encoding="utf-8") as f:
                html = f.read()
        except OSError:
            html = FALLBACK_HTML
        html = html.replace(TOKEN_PLACEHOLDER, token)
        resp = Response(html, status=200, content_type=MIME_TYPES[".html"])
        resp.set_cookie(cookie_name, cookie, httponly=True, samesite="Strict", path="/")
        return no_store(resp)

    def send_known(directory, filename, allowed=None):
        ext = os.path.splitext(filename)[1].lower()
        if ext not in MIME_TYPES or (allowed is not None and ext not in allowed):
            return error("not_found", 404)
        resp = send_from_directory(directory, filename, mimetype=MIME_TYPES[ext], max_age=0)
        resp.headers["Content-Type"] = MIME_TYPES[ext]
        return no_store(resp)

    @app.route("/static/<path:filename>")
    def static_file(filename):
        return send_known(static_dir, filename)

    @app.route("/fonts/<filename>")
    def font_file(filename):
        return send_known(fonts_dir, filename, FONT_EXTENSIONS)

    # -- API -----------------------------------------------------------------

    @app.route("/api/ping")
    def ping():
        return ok({"app": "plantimg", "name": APP_NAME, "version": engine.VERSION, "run_id": run_id})

    @app.route("/api/state")
    def state():
        return ok(session.state())

    @app.route("/api/dialog", methods=["POST"])
    def dialog():
        data = body_json()
        kind = data.get("kind")
        if kind not in dialogs.KINDS:
            return error("bad_kind", 400)
        initial = None
        with session.lock:
            if session.images:
                initial = list(session.images.values())[-1].folder
        out = dialogs.open_dialog(kind, initial_dir=initial, runner=dialog_runner, platform=dialog_platform)
        status = out["status"]
        if status in ("ok", "cancelled"):
            return ok({"status": status, "paths": out["paths"], "method": out["method"],
                       "message": out["message"], "advice": out["advice"]})
        http = 409 if status == "busy" else 503
        return error(status, http, out["message"], out["advice"], extra={"status": status, "tried": out["tried"]})

    @app.route("/api/open", methods=["POST"])
    def open_paths():
        data = body_json()
        return ok(session.open_paths(text=data.get("text"), paths=data.get("paths")))

    @app.route("/api/images/<image_id>/load", methods=["POST"])
    def load(image_id):
        # 본문은 없어도 됩니다. {'reload': true} 이면 지금 보는 사진이어도 파일을 다시 읽습니다(검증 U-02).
        reload = body_json().get("reload", False)
        if not isinstance(reload, bool):
            raise SessionError("bad_request", *ERRORS["bad_request"], status=400)
        return ok(session.request_load(image_id, reload=reload), 202)

    @app.route("/api/images/<image_id>")
    def image_info(image_id):
        return ok(session.info(image_id))

    @app.route("/api/images/<image_id>/tiles/<int:level>/<int:tx>_<int:ty>.jpg")
    def tile(image_id, level, tx, ty):
        data = session.tile(image_id, level, tx, ty)
        resp = Response(data, status=200, content_type="image/jpeg")
        resp.headers["Cache-Control"] = "private, max-age=86400"
        return resp

    @app.route("/api/images/<image_id>/scale", methods=["PUT"])
    def scale(image_id):
        return ok(session.set_scale(image_id, body_json()))

    @app.route("/api/images/<image_id>/scale/apply-folder", methods=["POST"])
    def apply_folder(image_id):
        data = body_json()
        return ok(session.apply_scale_to_folder(image_id, data.get("base_version")))

    @app.route("/api/images/<image_id>/analyze", methods=["POST"])
    def analyze(image_id):
        return ok(session.request_analysis(image_id, body_json()), 202)

    @app.route("/api/images/<image_id>/result")
    def result(image_id):
        return ok(session.result(image_id))

    @app.route("/api/images/<image_id>/outlines")
    def outlines(image_id):
        data, version = session.outlines(image_id)
        resp = Response(data, status=200, content_type="application/octet-stream")
        resp.headers["X-Plantimg-Version"] = str(version)
        resp.headers["Cache-Control"] = "no-store"
        return resp

    @app.route("/api/images/<image_id>/category-overlay")
    def category_overlay(image_id):
        data, version, aid = session.category_overlay(image_id, request.args.get("analysis"))
        resp = Response(data, status=200, content_type="image/png")
        resp.headers["X-Plantimg-Version"] = str(version)
        resp.headers["X-Plantimg-Analysis"] = str(aid)
        resp.headers["Cache-Control"] = "no-store"
        return resp

    @app.route("/api/images/<image_id>/samples", methods=["POST"])
    def samples(image_id):
        return ok(session.samples(image_id, body_json()))

    @app.route("/api/images/<image_id>/suggest-samples", methods=["POST"])
    def suggest_samples(image_id):
        body, status = session.suggest_samples(image_id, body_json())
        return ok(body, status)

    @app.route("/api/images/<image_id>/regions", methods=["POST"])
    def regions(image_id):
        return ok(session.regions(image_id, body_json()))

    @app.route("/api/images/<image_id>/recipe", methods=["POST"])
    def image_recipe(image_id):
        body, status = session.set_image_recipe(image_id, body_json())
        return ok(body, status)

    @app.route("/api/recipe", methods=["PUT"])
    def set_recipe():
        body, status = session.set_recipe(body_json())
        return ok(body, status)

    @app.route("/api/recipes", methods=["POST"])
    def save_recipe():
        return ok(session.save_recipe(body_json()))

    @app.route("/api/images/<image_id>/edit", methods=["POST"])
    def edit(image_id):
        return ok(session.edit(image_id, body_json()))

    @app.route("/api/images/<image_id>/undo", methods=["POST"])
    def undo(image_id):
        return ok(session.undo(image_id, body_json().get("base_version")))

    @app.route("/api/images/<image_id>/redo", methods=["POST"])
    def redo(image_id):
        return ok(session.redo(image_id, body_json().get("base_version")))

    @app.route("/api/images/<image_id>/remove", methods=["POST"])
    def remove(image_id):
        body_json()                  # 본문은 쓰지 않지만, 읽지 못하는 본문은 다른 POST 처럼 400 으로 답합니다
        return ok(session.remove_image(image_id))

    @app.route("/api/export", methods=["POST"])
    def export():
        data = body_json()
        return ok(session.request_export(data.get("image_ids"), data.get("definition")), 202)

    @app.route("/api/reveal", methods=["POST"])
    def reveal_folder():
        data = body_json()
        folder = session.export_folder(data.get("export_id"))
        if not os.path.isdir(folder):
            return error("export_missing", 404, extra={"folder": folder})
        try:
            reveal(folder)
        except OSError as e:
            return error("reveal_failed", 500, detail=str(e), extra={"folder": folder})
        return ok({"opened": True, "folder": folder})

    @app.route("/api/jobs/<job_id>")
    def job(job_id):
        return ok(session.job(job_id))

    # Phase 7 모두 분석(DESIGN_P7 2.4). 진행은 위 /api/jobs/<id> 를 'b<n>' 번호로 묻습니다
    @app.route("/api/batch/plan")
    def batch_plan():
        return ok(session.batch_plan(request.args.get("image_id")))

    @app.route("/api/batch", methods=["POST"])
    def batch_start():
        return ok(session.start_batch(body_json()), 202)

    @app.route("/api/batch/stop", methods=["POST"])
    def batch_stop():
        return ok(session.stop_batch(body_json()))

    return app
