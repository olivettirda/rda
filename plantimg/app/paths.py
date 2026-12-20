"""사진 경로 다루기(docs/PHASE4_PLAN.md 6장 '경로 붙여넣기', 8장 결과 폴더 이름).

두 층으로 나눴습니다.
- 글 정리(운영체제 파일 시스템을 보지 않음): split_pasted, normalize_path, clean_pasted_paths, same_file_key,
  is_absolute. flavor='windows' 이면 Windows 규칙(ntpath)으로, 'posix' 이면 posixpath 로 정리합니다. 기본은 지금
  운영체제입니다. 그래서 Linux 에서도 'D:\\사진\\…', '\\\\서버\\공유\\…' 꼴을 시험할 수 있습니다.
- 실제로 열기(지금 운영체제의 파일 시스템을 봄): list_folder_images, collect_images, open_pasted, sha256_file,
  make_result_folder.

사진 고르기 규칙
- 폴더는 하위 폴더를 보지 않습니다. 확장자가 png, tif, tiff, jpg, jpeg, bmp(대소문자 무관)인 파일만 엽니다.
  형식은 plantimg.api.read_image 가 파일 내용으로 다시 판별합니다(이 모듈은 사진을 읽지 않습니다).
- 폴더 안의 순서는 이름순이고, 이름 안의 숫자는 수 크기대로 비교합니다(자연 정렬: 현미_2 < 현미_10).
- 같은 파일은 한 번만 넣습니다. Windows 는 대소문자를 가리지 않으므로 그 규칙(ntpath.normcase)으로 비교합니다.
- 결과 폴더와 사진 폴더의 사이는 plantimg.export.source_out_relation 한 함수로 봅니다(내보내기도 같은 함수로
  막습니다. docs/DECISIONS.md P4-13). 열지 않는 경우는 셋입니다.
  (1) 사진 폴더가 결과 폴더와 같음, (3) 사진이 결과 폴더(results) 안에 있음 → 'in_results'.
      원본 폴더 안에 결과를 쓰게 되는 것을 막으려는 것입니다.
  (2) 결과 폴더가 사진 폴더 바로 아래에 있음(예: 사진을 실행.bat 옆, 곧 프로그램 폴더에 넣음) → 'holds_results'.
      그런 사진은 내보내기가 언제나 막히므로(검증 V4-03) 열기 전에 알려 사진을 새 폴더에 넣게 합니다.
  결과 폴더가 사진 폴더의 두 단계 이상 아래이면(예: 사진은 바탕 화면, 프로그램은 바탕 화면\\plantimg) 엽니다.
  사진 폴더 자체에는 아무것도 생기지 않기 때문입니다. 다만 거기까지 가는 폴더가 아직 없어서 결과 폴더를 만들면 사진
  폴더 바로 아래에 새 폴더가 생기는 경우는 열지 않습니다('holds_results_path'. 기본 배치에서는 생기지 않음).
- 열지 않은 것은 이유와 함께 'skipped' 에 적습니다. 이 모듈은 어떤 파일도 쓰거나 고치지 않습니다
  (make_result_folder 가 결과 폴더 하나를 만드는 것만 예외입니다).
"""

import datetime
import hashlib
import ntpath
import os
import posixpath
import re
import urllib.parse

__all__ = [
    "IMAGE_EXTENSIONS",
    "DEFAULT_RESULTS_DIR",
    "DEFAULT_MY_RECIPES_DIR",
    "DEFAULT_REGIONS_DIR",
    "NO_IMAGES_NOTE",
    "EMPTY_TEXT_MESSAGE",
    "EMPTY_TEXT_ADVICE",
    "SKIP_TEXT",
    "HOLDS_RESULTS_ADVICE",
    "RELATION_SKIP_CODES",
    "results_skip_code",
    "split_pasted",
    "normalize_path",
    "clean_pasted_paths",
    "same_file_key",
    "is_absolute",
    "is_image_name",
    "natural_key",
    "natural_sorted",
    "is_inside",
    "list_folder_images",
    "collect_images",
    "open_pasted",
    "result_folder_name",
    "make_result_folder",
    "sha256_file",
]

IMAGE_EXTENSIONS = (".png", ".tif", ".tiff", ".jpg", ".jpeg", ".bmp")

# 프로젝트의 결과 폴더(plantimg/app/paths.py 에서 두 단계 위가 프로젝트 폴더입니다).
DEFAULT_RESULTS_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "results")
# '내 레시피' 폴더(Phase 5 설계 2.6): 결과 폴더와 같은 뿌리(프로젝트 폴더)의 '내 레시피'. --results 와 상관없습니다
# (--results D:\결과 처럼 주면 결과 폴더의 상위가 드라이브 뿌리가 되므로 결과 폴더에서 끌어내지 않음).
DEFAULT_MY_RECIPES_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "내 레시피")
# 영역 파일 폴더(Phase 6 설계 4.4): '내 레시피'와 같은 뿌리의 '영역'. --results 를 바꿔도 따라가지 않습니다(B12).
DEFAULT_REGIONS_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "영역")

# 사진이 없는 폴더의 안내는 Phase 3 도구(tools/phase3_qa.py 의 NO_IMAGES_NOTE)와 같은 글입니다.
_NO_IMAGES_REASON = "이 폴더에서 사진(jpg·png·tif·bmp)을 찾지 못했습니다."
_NO_IMAGES_ADVICE = "입력 폴더가 맞는지, 사진 확장자가 맞는지 확인해 주십시오."
NO_IMAGES_NOTE = _NO_IMAGES_REASON + " " + _NO_IMAGES_ADVICE

# 붙여 넣은 글에서 경로를 하나도 찾지 못했을 때(서버가 오류 문구로 씁니다).
EMPTY_TEXT_MESSAGE = "붙여 넣은 글에서 경로를 찾지 못했습니다."
EMPTY_TEXT_ADVICE = "파일이나 폴더 경로를 붙여 넣어 주십시오."

# 결과 폴더가 사진 폴더에 붙어 있을 때의 할 일(화면의 내보내기 오류 'out_in_source' 도 같은 글을 씁니다).
HOLDS_RESULTS_ADVICE = "사진을 새 폴더에 넣은 뒤 그 폴더를 열어 주십시오."
# plantimg.export.source_out_relation 이 돌려준 사이 → 열지 않는 까닭 코드(결정 P4-13)
RELATION_SKIP_CODES = {
    "same": "in_results",
    "source_in_out": "in_results",
    "out_under_source": "holds_results",
    "out_made_in_source": "holds_results_path",
}

# 열지 않은 까닭: 코드 → (무엇이 안 됐는지, 할 일). 할 일이 없으면 빈 글입니다.
SKIP_TEXT = {
    "not_found": ("이 경로에 파일이나 폴더가 없습니다.", "경로를 다시 확인해 주십시오."),
    "not_absolute": ("전체 경로가 아닙니다.", "드라이브 글자나 \\\\서버 부터 시작하는 전체 경로를 붙여 넣어 주십시오."),
    "not_image": ("사진 파일이 아닙니다.", "PNG·TIFF·JPEG·BMP 파일을 골라 주십시오."),
    "subfolder": ("폴더 안의 폴더는 열지 않습니다.", "그 폴더를 따로 열어 주십시오."),
    "hidden": ("숨김 파일이라 열지 않았습니다.", ""),
    "in_results": ("프로그램의 결과 폴더 안에 있는 사진입니다.", "원본 사진이 있는 폴더를 열어 주십시오."),
    # 검증 R-01: 사진이 어디에 있든 따라 할 수 있는 권고로 둡니다(새 폴더는 결과 폴더를 담지 않음).
    "holds_results": ("프로그램이 결과 폴더를 두는 폴더에 있는 사진입니다.", HOLDS_RESULTS_ADVICE),
    "holds_results_path": ("프로그램이 결과 폴더를 만들면 사진이 있는 폴더에 새 폴더가 생깁니다.", HOLDS_RESULTS_ADVICE),
    "duplicate": ("이미 목록에 넣은 사진입니다.", ""),
    "already_open": ("이미 열린 사진입니다.", ""),
    "folder_unreadable": ("이 폴더를 읽지 못했습니다.", "폴더를 열 권한이 있는지 확인해 주십시오."),
    "no_images": (_NO_IMAGES_REASON, _NO_IMAGES_ADVICE),
}

# 붙여넣기에 섞여 오는 보이지 않는 글자(방향 표시 등). 파일 속성 창에서 경로를 복사하면 앞에 U+202A 가 붙습니다.
_INVISIBLE = "\ufeff\u200b\u200c\u200d\u200e\u200f\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069"
# 경로 하나를 통째로 감쌀 때만 벗기는 따옴표 짝(큰따옴표는 줄을 나눌 때 따로 처리합니다).
_WRAP_PAIRS = (("'", "'"), ("\u201c", "\u201d"), ("\u2018", "\u2019"))
_NUMBER = re.compile(r"(\d+)")


# ---------------------------------------------------------------------------
# 글 정리(파일 시스템을 보지 않음)
# ---------------------------------------------------------------------------

def _flavor(flavor):
    """'windows' 나 'posix' 를 돌려줍니다. None 이면 지금 운영체제입니다."""
    if flavor is None:
        return "windows" if os.name == "nt" else "posix"
    if flavor not in ("windows", "posix"):
        raise ValueError("flavor 는 'windows', 'posix', None 가운데 하나여야 합니다. 받은 값: %r" % (flavor,))
    return flavor


def _strip_piece(text):
    """앞뒤 공백·보이지 않는 글자, 경로 전체를 감싼 작은따옴표·둥근 따옴표를 벗깁니다."""
    text = text.strip().strip(_INVISIBLE).strip()
    changed = True
    while changed and len(text) >= 2:
        changed = False
        for left, right in _WRAP_PAIRS:
            if text.startswith(left) and text.endswith(right):
                text = text[len(left):len(text) - len(right)].strip().strip(_INVISIBLE).strip()
                changed = True
                break
    return text


def _split_line(line):
    """한 줄을 경로 조각들로 나눕니다(큰따옴표 규칙은 split_pasted 의 설명)."""
    pieces = []
    cur = []
    in_quote = False
    after_close = False
    for ch in line:
        if ch == '"':
            if in_quote:
                in_quote = False
                after_close = True
                continue
            # 여는 따옴표: 앞 글이 빈칸으로 끝났으면 새 경로, 바로 붙어 있으면 이어 붙입니다.
            text = "".join(cur)
            if not text.strip():
                cur = []
            elif text[-1].isspace():
                pieces.append(text)
                cur = []
            in_quote = True
            after_close = False
            continue
        if in_quote:
            cur.append(ch)
            continue
        if after_close and ch.isspace():
            pieces.append("".join(cur))
            cur = []
        after_close = False
        cur.append(ch)
    pieces.append("".join(cur))
    return pieces


def _from_file_url(text):
    """'file:///D:/사진/a.tif' 같은 주소를 경로로 바꿉니다. 주소가 아니면 그대로 돌려줍니다."""
    if not text[:5].lower() == "file:":
        return text
    parsed = urllib.parse.urlsplit(text)
    path = None
    # %XX 는 UTF-8 로 풉니다. 풀리지 않으면 cp949(한국어 Windows 의 옛 글자표)로 한 번 더 풀어 보고, 그래도 안 되면
    # 받은 글을 그대로 돌려줍니다. 그 줄만 '전체 경로가 아님'이나 '없음'으로 건너뛰고 다른 줄은 엽니다(검증 SEC-02).
    for encoding in ("utf-8", "cp949"):
        try:
            path = urllib.parse.unquote(parsed.path, encoding=encoding, errors="strict")
            break
        except UnicodeDecodeError:
            continue
    if path is None:
        return text
    host = parsed.netloc
    if host and host.lower() != "localhost":
        return "\\\\" + host + path.replace("/", "\\")          # file://서버/공유/a.tif
    if re.match(r"^/[A-Za-z]:", path):
        return path[1:]                                         # file:///D:/사진 → D:/사진
    return path


def split_pasted(text):
    """붙여 넣은 글을 경로 조각 목록으로 나눕니다(정리 전. 파일 시스템을 보지 않음).

    규칙
    - 줄마다 나눕니다(CRLF, LF, CR 모두). 빈 줄은 버립니다.
    - 앞뒤 공백과 보이지 않는 방향 표시 글자(U+202A 등)를 지웁니다.
    - 큰따옴표: 따옴표 안은 한 경로입니다. 따옴표 밖의 빈칸은 따옴표로 감싼 경로를 서로 나눕니다.
      따옴표 없이 쓴 경로 안의 빈칸은 나누지 않습니다('D:\\사진\\2026 현미 (1차)' 는 한 경로).
      바로 붙은 조각은 이어 붙입니다('"D:\\사진"\\a.tif' → 'D:\\사진\\a.tif'). 닫히지 않은 따옴표는 버립니다.
    - 경로 하나를 통째로 감싼 작은따옴표('…')와 둥근 따옴표(“…”, ‘…’)도 벗깁니다.
    - 'file:///D:/…' 꼴 주소는 경로로 바꿉니다(%XX 는 UTF-8 로 풂. 안 되면 cp949, 그래도 안 되면 받은 글 그대로).
    끝의 '\\' 정리와 구분자 정리는 normalize_path 가 합니다.

    매개변수: text(str). None 이나 빈 글이면 빈 목록입니다.
    돌려주는 값: list[str] 경로 조각(붙여 넣은 순서).
    """
    if text is None:
        return []
    if not isinstance(text, str):
        raise ValueError("붙여 넣은 글은 문자열이어야 합니다. 받은 자료형: %s" % type(text).__name__)
    out = []
    for line in text.splitlines():
        for piece in _split_line(line):
            piece = _strip_piece(piece)
            if piece:
                piece = _strip_piece(_from_file_url(piece))
            if piece:
                out.append(piece)
    return out


def normalize_path(piece, flavor=None):
    """경로 조각 하나를 정리합니다(파일 시스템을 보지 않음).

    flavor='windows'(ntpath 규칙)
    - '/' 를 '\\' 로 바꾸고, 겹친 구분자와 '.', '..' 를 정리합니다(ntpath.normpath).
    - 끝의 '\\' 를 지웁니다. 다만 드라이브 뿌리('D:\\')와 공유 뿌리('\\\\서버\\공유\\')는 그대로 둡니다.
    - 'D:' 만 있으면 'D:\\' 로 봅니다. 드라이브 글자는 대문자로 씁니다.
    - '\\\\?\\' 와 '\\\\.\\' 로 시작하는 경로는 Windows 가 글자 그대로 쓰므로 끝의 '\\' 만 지웁니다.
    flavor='posix': posixpath.normpath(끝의 '/' 를 지우고 겹친 '/' 와 '.', '..' 를 정리).
    flavor=None: 지금 운영체제(Windows 면 'windows', 아니면 'posix').

    돌려주는 값: 정리한 경로(str). 빈 조각이면 빈 글.
    """
    fl = _flavor(flavor)
    piece = _strip_piece(piece or "")
    if not piece:
        return ""
    if fl == "posix":
        return posixpath.normpath(piece)
    if piece.startswith("\\\\?\\") or piece.startswith("\\\\.\\"):
        drive, rest = ntpath.splitdrive(piece)
        while len(rest) > 1 and rest.endswith("\\"):
            rest = rest[:-1]
        return drive + rest
    path = ntpath.normpath(piece)
    drive, rest = ntpath.splitdrive(path)
    if len(drive) == 2 and drive[1] == ":":
        drive = drive.upper()
        if rest == "":
            rest = "\\"
    return drive + rest


def is_absolute(path, flavor=None):
    """전체 경로인지 봅니다(파일 시스템을 보지 않음).

    windows: 'D:\\…'(드라이브 + 뿌리) 또는 '\\\\서버\\공유…'. 'D:사진'(드라이브 안 상대 경로)과 '\\사진'(드라이브 없는
    뿌리)은 전체 경로가 아닙니다. 파이썬 판마다 ntpath.isabs 의 답이 다르므로 이 규칙을 직접 씁니다.
    posix: '/' 로 시작하면 전체 경로입니다.
    """
    fl = _flavor(flavor)
    if not path:
        return False
    if fl == "posix":
        return path.startswith("/")
    path = path.replace("/", "\\")
    drive, rest = ntpath.splitdrive(path)
    if drive.startswith("\\\\"):
        parts = drive.split("\\")
        return len(parts) >= 4 and bool(parts[2]) and bool(parts[3])
    return len(drive) == 2 and drive[1] == ":" and rest.startswith("\\")


def same_file_key(path, flavor=None):
    """같은 파일인지 비교할 열쇠 글자. 열쇠가 같으면 같은 파일로 봅니다.

    windows: ntpath.normcase(normalize_path(path)) — 대소문자를 가리지 않고, '/' 와 '\\' 를 같게 봅니다.
    posix: normalize_path(path) 그대로(대소문자를 가림).
    상대 경로는 정리만 하고 지금 폴더에 붙이지 않습니다. 실제 파일을 열 때는 전체 경로를 넘겨 주십시오.
    """
    fl = _flavor(flavor)
    norm = normalize_path(path, fl)
    if fl == "windows":
        return ntpath.normcase(norm)
    return norm


def clean_pasted_paths(text, flavor=None):
    """붙여 넣은 글 → 정리한 경로 목록(split_pasted + normalize_path, 같은 경로는 처음 것 하나만).

    같은 경로인지는 same_file_key 로 봅니다(windows 는 대소문자 무시). 파일 시스템을 보지 않습니다.
    돌려주는 값: list[str](붙여 넣은 순서).
    """
    fl = _flavor(flavor)
    seen = set()
    out = []
    for piece in split_pasted(text):
        norm = normalize_path(piece, fl)
        if not norm:
            continue
        key = same_file_key(norm, fl)
        if key in seen:
            continue
        seen.add(key)
        out.append(norm)
    return out


def is_image_name(name):
    """파일 이름의 확장자가 IMAGE_EXTENSIONS 가운데 하나인지(대소문자 무관)."""
    return os.path.splitext(name)[1].lower() in IMAGE_EXTENSIONS


def natural_key(name):
    """자연 정렬 열쇠: 이름 안의 숫자는 수 크기대로, 글자는 대소문자를 가리지 않고 비교합니다.

    숫자 조각은 글자 조각보다 앞에 옵니다. 수가 같으면(현미_01 과 현미_1) 원래 이름으로 순서를 정합니다.
    """
    parts = []
    for i, chunk in enumerate(_NUMBER.split(name)):
        if i % 2:
            parts.append((0, int(chunk), ""))
        elif chunk:
            parts.append((1, 0, chunk.casefold()))
    return (tuple(parts), name.casefold(), name)


def natural_sorted(names):
    """natural_key 로 정렬한 새 목록."""
    return sorted(names, key=natural_key)


# ---------------------------------------------------------------------------
# 실제로 열기(지금 운영체제의 파일 시스템)
# ---------------------------------------------------------------------------

def is_inside(child, parent):
    """child 가 parent 와 같거나 그 안에 있는지(지금 운영체제, 링크를 따라간 실제 경로로 비교)."""
    try:
        c = os.path.normcase(os.path.realpath(child))
        p = os.path.normcase(os.path.realpath(parent))
    except (OSError, ValueError):
        return False
    if c == p:
        return True
    return c.startswith(p.rstrip(os.sep) + os.sep)


def results_skip_code(folder, results_dir):
    """사진 폴더(folder)의 사진을 열지 않는 까닭 코드('in_results', 'holds_results', 'holds_results_path')나 None.

    판정은 plantimg.export.source_out_relation(folder, results_dir) 하나로 합니다(내보내기와 같은 함수, 결정 P4-13).
    results_dir 이 None 이면 보지 않고 None 을 돌려줍니다.
    """
    if results_dir is None:
        return None
    from ..export import source_out_relation          # 무거운 엔진 모듈이라 부를 때만 불러옵니다
    return RELATION_SKIP_CODES.get(source_out_relation(folder, results_dir))


def _file_skip_code(path, results_dir):
    """사진 파일 하나를 열지 않는 까닭 코드나 None. 파일의 폴더로 판정합니다(results_skip_code).

    파일이 링크이면 실제 파일이 결과 폴더 안에 있는지도 봅니다(결과 폴더 안의 그림을 가리키는 링크를 열지 않게)."""
    if results_dir is None:
        return None
    code = results_skip_code(os.path.dirname(os.path.abspath(path)), results_dir)
    if code is None and os.path.islink(path):
        if results_skip_code(os.path.dirname(os.path.realpath(path)), results_dir) == "in_results":
            code = "in_results"
    return code


def _skip(code, path, name=None):
    reason, advice = SKIP_TEXT[code]
    return {"name": name if name is not None else (os.path.basename(path) or path), "path": path,
            "code": code, "reason": reason, "advice": advice}


def _image_entry(path):
    path = os.path.abspath(path)
    return {"path": path, "name": os.path.basename(path), "folder": os.path.dirname(path),
            "key": same_file_key(path)}


def list_folder_images(folder, results_dir=DEFAULT_RESULTS_DIR):
    """폴더 하나에서 사진을 고릅니다(하위 폴더는 보지 않음). 지금 운영체제의 파일 시스템을 봅니다.

    돌려주는 값: (images, skipped)
        images  : 사진 전체 경로 목록(자연 정렬).
        skipped : 열지 않은 것 [{'name', 'path', 'code', 'reason', 'advice'}](자연 정렬). code 는 SKIP_TEXT 의 열쇠
                  ('subfolder', 'hidden', 'not_image', 'in_results', 'holds_results', 'holds_results_path',
                  'folder_unreadable', 'no_images').
                  사진이 하나도 없으면 폴더 자신을 'no_images' 로 넣습니다(Phase 3 도구와 같은 안내).
    '.' 으로 시작하는 이름(macOS 가 USB 에 남기는 '._현미.tif' 등)은 'hidden' 입니다.
    폴더가 results_dir 과 같거나 그 안이면 그 폴더 하나를 'in_results' 로, results_dir 이 이 폴더 바로 아래이면
    'holds_results' 로 적고 끝냅니다(results_skip_code, 결정 P4-13). results_dir 이 이 폴더의 두 단계 이상 아래이면
    엽니다. results_dir=None 이면 보지 않습니다.
    """
    folder = os.path.abspath(folder)
    code = results_skip_code(folder, results_dir)
    if code is not None:
        return [], [_skip(code, folder)]
    try:
        with os.scandir(folder) as it:
            entries = {e.name: e for e in it}       # Windows 에서는 파일 종류를 목록과 함께 받아 네트워크 폴더에서 빠릅니다
    except OSError:
        return [], [_skip("folder_unreadable", folder)]
    images, skipped = [], []
    for name in natural_sorted(entries):
        entry = entries[name]
        full = os.path.join(folder, name)
        try:
            is_dir = entry.is_dir()
            is_file = entry.is_file()
        except OSError:
            is_dir = is_file = False
        if is_dir:
            skipped.append(_skip("subfolder", full, name))
        elif name.startswith("."):
            skipped.append(_skip("hidden", full, name))
        elif not is_image_name(name):
            skipped.append(_skip("not_image", full, name))
        elif not is_file:
            skipped.append(_skip("not_found", full, name))
        else:
            images.append(full)
    if not images:
        skipped.append(_skip("no_images", folder))
    return images, skipped


def collect_images(paths, results_dir=DEFAULT_RESULTS_DIR, known_keys=()):
    """경로 목록(파일이나 폴더)에서 열 사진을 모읍니다. 지금 운영체제의 파일 시스템을 봅니다.

    매개변수
        paths      : 경로 문자열 목록(대화상자 결과나 clean_pasted_paths 결과). 지금 운영체제 규칙으로 다시 정리합니다.
        results_dir: 이 폴더 안의 사진('in_results')과, 이 폴더를 바로 아래에 둔 폴더의 사진('holds_results')은 열지
                     않습니다(기본: 프로젝트의 results. 판정은 results_skip_code, 결정 P4-13). 이 폴더가 사진 폴더의
                     두 단계 이상 아래이면 엽니다. None 이면 보지 않습니다.
        known_keys : 이미 열린 사진의 same_file_key 모음. 여기 있는 사진은 'already_open' 으로 건너뜁니다.

    돌려주는 값: dict
        'images'  : [{'path': 전체 경로, 'name': 파일 이름, 'folder': 폴더, 'key': same_file_key}] 넣을 순서
                    (붙여 넣은 순서, 폴더 안은 자연 정렬). 같은 파일은 한 번만 있습니다.
        'skipped' : [{'name', 'path', 'code', 'reason', 'advice'}] 열지 않은 것과 그 이유(SKIP_TEXT).
    """
    known = set(known_keys or ())
    seen = set()
    images, skipped = [], []

    def add(path, from_folder):
        entry = _image_entry(path)
        if entry["key"] in known:
            skipped.append(_skip("already_open", entry["path"]))
        elif entry["key"] in seen:
            if not from_folder:
                skipped.append(_skip("duplicate", entry["path"]))
        else:
            seen.add(entry["key"])
            images.append(entry)

    for raw in paths:
        path = normalize_path(raw)
        if not path:
            continue
        if not is_absolute(path):
            skipped.append(_skip("not_absolute", path))
        elif os.path.isdir(path):
            found, skip = list_folder_images(path, results_dir)
            skipped.extend(skip)
            for p in found:
                add(p, True)
        elif os.path.isfile(path):
            if not is_image_name(path):
                skipped.append(_skip("not_image", path))
            else:
                code = _file_skip_code(path, results_dir)
                if code is not None:
                    skipped.append(_skip(code, path))
                else:
                    add(path, False)
        else:
            skipped.append(_skip("not_found", path))
    return {"images": images, "skipped": skipped}


def open_pasted(text, results_dir=DEFAULT_RESULTS_DIR, known_keys=()):
    """붙여 넣은 글을 정리해(clean_pasted_paths, 지금 운영체제 규칙) collect_images 로 모읍니다.

    돌려주는 값: collect_images 의 dict 에 'pieces'(정리한 경로 목록)를 더한 것.
    pieces 가 비었으면 서버는 EMPTY_TEXT_MESSAGE·EMPTY_TEXT_ADVICE 로 알립니다.
    """
    pieces = clean_pasted_paths(text)
    out = collect_images(pieces, results_dir=results_dir, known_keys=known_keys)
    out["pieces"] = pieces
    return out


# ---------------------------------------------------------------------------
# 결과 폴더 이름과 SHA-256
# ---------------------------------------------------------------------------

_BAD_NAME_CHARS = '<>:"/\\|?*'


def result_folder_name(recipe_name, now=None, taken=()):
    """결과 폴더 이름: '<YYYYMMDD_HHMMSS>_<레시피 이름>'(계획 8장). 파일 시스템을 보지 않습니다.

    - 레시피 이름의 빈칸은 '_' 로 바꿉니다('종자 형태' → '종자_형태'). Windows 파일 이름에 쓸 수 없는
      글자(<>:"/\\|?* 와 제어 문자)도 '_' 로 바꾸고, 끝의 '.' 과 빈칸은 지웁니다.
    - taken(이미 있는 이름 모음)에 같은 이름이 있으면(대소문자 무시) '_2', '_3', … 을 붙입니다(같은 초에 두 번).
    - now: datetime.datetime(None 이면 지금 시각, 컴퓨터의 지역 시각).
    이름 규칙은 plantimg/export.py 의 export_folder_name 한 곳에 있고, 이 함수는 그것을 부르는 얇은 감싸개입니다
    (검증 V4-10). 새 코드는 plantimg.export 쪽(export_folder_name, make_export_folder)을 쓰십시오.

    예외: ValueError(레시피 이름이 빈 글이거나 문자열이 아님, now 가 datetime 이 아님).
    """
    from ..export import export_folder_name          # 무거운 엔진 모듈이라 부를 때만 불러옵니다
    if not isinstance(recipe_name, str) or not recipe_name.strip():
        raise ValueError("레시피 이름은 빈 글이 아닌 문자열이어야 합니다. 받은 값: %r" % (recipe_name,))
    if now is None:
        now = datetime.datetime.now()
    if not isinstance(now, datetime.datetime):
        raise ValueError("now 는 datetime.datetime 이나 None 이어야 합니다. 받은 값: %r" % (now,))
    base = export_folder_name(recipe_name, now)
    used = {str(t).lower() for t in (taken or ())}
    name = base
    k = 2
    while name.lower() in used:
        name = "%s_%d" % (base, k)
        k += 1
    return name


def make_result_folder(results_root, recipe_name, now=None):
    """results_root 아래에 결과 폴더를 새로 만들고 (전체 경로, 이름)을 돌려줍니다.

    이름은 result_folder_name 규칙입니다. 같은 이름이 이미 있으면 '_2', '_3', … 을 붙입니다(만드는 순간에 확인하므로
    동시에 두 번 불러도 같은 폴더를 함께 쓰지 않습니다). results_root 가 없으면 만듭니다.
    plantimg.export.make_export_folder 를 부르는 얇은 감싸개입니다(검증 V4-10). 새 코드는 그 함수를 쓰십시오.
    예외: OSError(폴더를 만들 수 없을 때), ValueError(result_folder_name 과 같음).
    """
    from ..export import make_export_folder
    result_folder_name(recipe_name, now)              # 예전과 같은 입력 확인(같은 ValueError 글)
    return make_export_folder(results_root, recipe_name, now)


def sha256_file(path, chunk_size=1 << 20):
    """파일의 SHA-256(16진 소문자 64글자)을 조각(기본 1 MiB)으로 읽어 셉니다. 파일을 고치지 않습니다.

    예외: OSError(파일을 열거나 읽지 못할 때), ValueError(chunk_size 가 1 보다 작을 때).
    """
    if int(chunk_size) < 1:
        raise ValueError("chunk_size 는 1 이상이어야 합니다. 받은 값: %r" % (chunk_size,))
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            block = f.read(int(chunk_size))
            if not block:
                break
            h.update(block)
    return h.hexdigest()
