"""영역 파일(Phase 6 설계 4.4): 직접 그린 배 영역을 사진마다 한 JSON 파일로 읽고 씁니다.

자리와 이름
    폴더는 Session(regions_dir=...)(기본 plantimg.app.paths.DEFAULT_REGIONS_DIR = <저장소 뿌리>/영역)입니다.
    파일 이름은 '<원본 파일 이름(확장자 포함)>_<SHA-256 16진 앞 12자리>.json' 입니다(file_name).
    원본 사진 폴더에는 쓰지 않습니다. 그 판정(export.source_out_relation)은 세션이 합니다(설계 3.12 의 1).

꼴(format 'plantimg.regions/1')은 설계 4.4 의 dict 그대로이고, 꼭짓점은 원본 픽셀 좌표입니다
(COORDINATES_TEXT). 쓰기는 같은 폴더의 임시 파일에 쓴 뒤 os.replace 로 바꿉니다(utf-8, ensure_ascii=False,
indent=1, 끝에 줄바꿈 하나). 파이썬 내장 open 만 쓰므로 한글 경로에서도 됩니다(cv2 함정과 무관).

읽기(read_regions)는 설계 4.4 의 (가)(나)(다)를 따릅니다.
    (가) '<이름>_<sha12>.json' 이 있고 JSON 이 맞으며 image.sha256 이 이 사진과 같음 → 영역을 읽음
         (꼭짓점 검사를 다시 하고 틀린 영역은 버림, 앞 MAX_REGIONS 개만, id 가 'r<양의 정수>' 가 아니거나
         겹치면 모두 r1, r2, … 로 새로 매김). state 'loaded' 또는 'loaded_some'.
    (나) 그 파일은 있지만 JSON 이 깨졌거나 sha256 이 다름 → 'blocked'(덮어쓰지 않음)
    (다) 그 파일은 없고 이름만 같은 파일(정규식 '^<re.escape(이름)>_[0-9a-f]{12}\\.json$')이 있음 → 'mismatch'
    그 밖 → 'none'
"""

import json
import os
import re
import shutil
import tempfile

import numpy as np

from ..parts import clean_points, polygon_problem

__all__ = [
    "REGIONS_FORMAT",
    "MAX_REGIONS",
    "COORDINATES_TEXT",
    "REGION_FILE_TEXTS",
    "REGION_FILE_STATES",
    "file_name",
    "region_path",
    "region_message",
    "frozen_points",
    "read_regions",
    "write_regions",
    "remove_regions",
    "backup_regions",
]

REGIONS_FORMAT = "plantimg.regions/1"
MAX_REGIONS = 2000                 # 한 사진의 영역 상한(설계 4.1·C-13)
COORDINATES_TEXT = ("원본 픽셀 좌표입니다. 픽셀 (열 c, 행 r)은 [c, c+1) × [r, r+1)입니다. 꼭짓점을 차례로 이은 닫힌 "
                    "다각형이고 마지막 꼭짓점 다음은 첫 꼭짓점입니다. 픽셀 중심이 다각형 안에 드는 픽셀을 영역으로 셉니다.")
REGION_FILE_STATES = ("none", "loaded", "loaded_some", "saved", "mismatch", "blocked", "in_source", "duplicate",
                      "failed")
# 상태별 화면 글(설계 4.4 표). 존댓말, 느낌표 없음.
REGION_FILE_TEXTS = {
    "none": "",
    "loaded": "저장해 둔 영역 %d개를 읽었습니다.",
    "loaded_some": ("저장해 둔 영역 %d개를 읽었습니다. 읽지 않은 영역이 %d개 있습니다(꼭짓점이 맞지 않음 %d개, 한 사진 상한 "
                    "2000개를 넘음 %d개). 원래 파일은 처음 저장할 때 '.bak' 로 남깁니다."),
    "saved": "",
    "mismatch": "이름이 같은 사진의 영역 파일이 있지만 사진 내용이 달라 읽지 않았습니다.",
    "blocked": ("영역 파일 '%s'을(를) 읽지 못했거나 이 프로그램이 읽은 적이 없는 파일이라 덮어쓰지 않았습니다. "
                "파일을 옮기거나 지운 뒤 다시 그려 주십시오."),
    "in_source": ("영역 파일 폴더가 원본 사진 폴더 안이라 영역을 파일에 저장하지 않습니다. 프로그램을 --regions 로 다른 "
                  "폴더를 정해 다시 실행해 주십시오."),
    "duplicate": ("같은 사진('%s')을 다른 폴더에서도 열어 그 사진이 이 영역 파일을 씁니다. 이 사진의 영역은 파일에 "
                  "저장하지 않습니다."),
    "failed": "영역을 파일에 저장하지 못했습니다(%s). 이번 영역은 프로그램을 닫기 전까지만 남습니다.",
}
# 영역을 읽어 배 재는 법을 '직접 그리기'로 두었을 때 읽은 글 뒤에 붙이는 글(검증 UI-P6-05)
REGION_LOADED_SOURCE_TEXT = "배 재는 법을 '직접 그리기'로 두었습니다."
_ID_RE = re.compile(r"^r([1-9][0-9]*)$")


def file_name(name, sha256):
    """영역 파일 이름: '<원본 이름>_<SHA-256 앞 12자리>.json'."""
    return "%s_%s.json" % (name, str(sha256)[:12])


def region_path(folder, name, sha256):
    return os.path.join(folder, file_name(name, sha256))


def region_message(state, *args):
    """상태 글(REGION_FILE_TEXTS). %d·%s 자리가 있으면 args 로 채웁니다."""
    text = REGION_FILE_TEXTS[state]
    return text % args if args else text


def frozen_points(points):
    """꼭짓점 목록 → 읽기 전용 float64 (n, 2) 배열(설계 3.2: 영역 dict 는 만든 뒤 바꾸지 않음)."""
    arr = np.array(points, dtype=np.float64).reshape(-1, 2)
    arr.setflags(write=False)
    return arr


def _same_name_files(folder, name):
    pat = re.compile("^" + re.escape(name) + r"_[0-9a-f]{12}\.json$")
    try:
        return sorted(f for f in os.listdir(folder) if pat.match(f))
    except OSError:
        return []


def read_regions(folder, name, sha256, shape=None):
    """영역 파일을 읽습니다(설계 4.4 의 읽기).

    shape : 원본 영상의 (세로, 가로). 꼭짓점 검사(parts.polygon_problem)에 씁니다. None 이면 파일의
            image.height·width 를 씁니다(구현 중 더한 인자, 설계 '구현 중 바꾼 것').
    돌려주는 값: (regions, state, message, counts)
        regions : [{'id', 'points'(읽기 전용 배열), 'drawn_at'}, ...] ((가)가 아니면 빈 목록)
        state   : 'none' | 'loaded' | 'loaded_some' | 'blocked' | 'mismatch'
        counts  : {'read', 'bad_points', 'over_limit', 'serial', 'renumbered'}
    파일을 고치지 않습니다.
    """
    counts = {"read": 0, "bad_points": 0, "over_limit": 0, "serial": 0, "renumbered": False}
    fname = file_name(name, sha256)
    path = os.path.join(folder, fname)
    if not os.path.isfile(path):
        if _same_name_files(folder, name):
            return [], "mismatch", region_message("mismatch"), counts
        if os.path.exists(path):          # 같은 이름의 폴더 등: 덮어쓰지 않음
            return [], "blocked", region_message("blocked", fname), counts
        return [], "none", region_message("none"), counts
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict) or data.get("format") != REGIONS_FORMAT:
            raise ValueError("format")
        image = data.get("image")
        if not isinstance(image, dict) or image.get("sha256") != sha256:
            raise ValueError("sha256")
        items = data.get("regions")
        if not isinstance(items, list):
            raise ValueError("regions")
    except (OSError, ValueError, UnicodeDecodeError):
        return [], "blocked", region_message("blocked", fname), counts
    if shape is None:
        try:
            shape = (int(image["height"]), int(image["width"]))
        except (KeyError, TypeError, ValueError):
            return [], "blocked", region_message("blocked", fname), counts
    good = []
    for item in items:
        if not isinstance(item, dict) or polygon_problem(item.get("points"), shape) is not None:
            counts["bad_points"] += 1
            continue
        drawn = item.get("drawn_at")
        good.append({"id": item.get("id"), "points": frozen_points(clean_points(item["points"])),
                     "drawn_at": drawn if isinstance(drawn, str) else ""})
    if len(good) > MAX_REGIONS:
        counts["over_limit"] = len(good) - MAX_REGIONS
        good = good[:MAX_REGIONS]
    ids = [g["id"] for g in good]
    nums = [_ID_RE.match(i).group(1) if isinstance(i, str) and _ID_RE.match(i) else None for i in ids]
    if any(n is None for n in nums) or len(set(ids)) != len(ids):
        for k, g in enumerate(good, start=1):
            g["id"] = "r%d" % k
        counts["renumbered"] = True
        counts["serial"] = len(good)
    else:
        counts["serial"] = max((int(n) for n in nums), default=0)
    counts["read"] = len(good)
    dropped = counts["bad_points"] + counts["over_limit"]
    if dropped:
        return good, "loaded_some", region_message("loaded_some", len(good), dropped, counts["bad_points"],
                                                   counts["over_limit"]), counts
    if not good:
        # 영역이 0개인 파일(이 프로그램은 0개면 지우므로 다른 곳에서 만든 파일): 읽었고 덮어써도 잃을 것이 없음
        return good, "loaded", region_message("loaded", 0), counts
    return good, "loaded", region_message("loaded", len(good)), counts


def write_regions(folder, record):
    """영역 파일을 씁니다(임시 파일 → os.replace). record 는 설계 4.4 꼴 dict. 쓴 경로를 돌려줍니다.
    폴더가 없으면 만듭니다. 실패하면 OSError(임시 파일은 지움)."""
    image = record["image"]
    path = region_path(folder, image["name"], image["sha256"])
    os.makedirs(folder, exist_ok=True)
    text = json.dumps(record, ensure_ascii=False, indent=1) + "\n"
    fd, tmp = tempfile.mkstemp(prefix=".regions_", suffix=".tmp", dir=folder)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise
    return path


def remove_regions(folder, name, sha256):
    """영역 파일을 지웁니다(영역이 0개가 되었을 때). 없으면 아무것도 하지 않습니다. 실패하면 OSError."""
    path = region_path(folder, name, sha256)
    if os.path.isfile(path):
        os.remove(path)


def backup_regions(folder, name, sha256):
    """'<파일 이름>.bak' 를 만듭니다(이미 있으면 그대로 둠, 설계 3.12 의 4). 실패하면 OSError."""
    path = region_path(folder, name, sha256)
    bak = path + ".bak"
    if os.path.isfile(path) and not os.path.exists(bak):
        shutil.copy2(path, bak)
    return bak
