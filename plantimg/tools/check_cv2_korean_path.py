"""이 PC 에서 cv2.imread / cv2.imwrite 에 한글 경로를 직접 넣으면 어떻게 되는지 보여 줍니다.

plantimg.api 의 read_image / write_image 가 왜 필요한지 기록해 두려는 스크립트입니다
(docs/PROMPTS.md Phase 1 의 3번). 운영체제·파이썬·OpenCV 버전과 함께 결과를 출력합니다.

실행(프로젝트 폴더에서):
    python tools/check_cv2_korean_path.py
    python tools/check_cv2_korean_path.py --dir D:\\임시      (시험 파일을 만들 폴더를 정할 때)

시험 파일은 임시 폴더에 만들고 끝나면 지웁니다. 사용자의 사진은 건드리지 않습니다.
"""

from __future__ import annotations

import argparse
import locale
import os
import platform
import shutil
import sys
import tempfile

import cv2
import numpy as np

# tools/ 에서 바로 실행해도 plantimg 를 찾을 수 있게 프로젝트 폴더를 경로에 넣습니다.
_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from plantimg.io import read_image, write_image  # noqa: E402

KOREAN_DIR = "한글 폴더 (1)"
KOREAN_NAME = "현미 600dpi (2).png"
ASCII_DIR = "ascii_dir"
ASCII_NAME = "grain_600dpi.png"


def _windows_code_page():
    """Windows 의 ANSI 코드 페이지 번호를 돌려줍니다(한글 Windows 는 보통 949). 다른 운영체제면 None."""
    if os.name != "nt":
        return None
    try:
        import ctypes

        return int(ctypes.windll.kernel32.GetACP())
    except Exception:  # noqa: BLE001  (정보 출력용이라 어떤 실패든 건너뜁니다)
        return None


def _try(label, func, show=str):
    """func 를 실행해 결과를 한 줄로 출력하고 (성공 여부, 결과) 를 돌려줍니다.

    show 는 결과를 한 줄 글로 바꾸는 함수입니다(배열 전체가 찍히지 않게 합니다).
    """
    try:
        result = func()
    except Exception as e:  # noqa: BLE001  (무엇이 나오는지 보여 주는 것이 목적입니다)
        print(f"  {label}: 예외 {type(e).__name__}: {str(e).strip().splitlines()[-1][:150]}")
        return False, None
    print(f"  {label}: {show(result)}")
    return True, result


def main():
    parser = argparse.ArgumentParser(description="cv2.imread / cv2.imwrite 의 한글 경로 동작 확인")
    parser.add_argument("--dir", default=None, help="시험 파일을 만들 폴더(기본: 시스템 임시 폴더)")
    args = parser.parse_args()

    print("[환경]")
    print(f"  운영체제: {platform.platform()}")
    print(f"  파이썬: {platform.python_version()} ({sys.executable})")
    print(f"  OpenCV(cv2): {cv2.__version__}")
    print(f"  numpy: {np.__version__}")
    print(f"  파일 이름 인코딩(sys.getfilesystemencoding): {sys.getfilesystemencoding()}")
    print(f"  기본 문자 인코딩(locale): {locale.getpreferredencoding(False)}")
    acp = _windows_code_page()
    if acp is not None:
        print(f"  Windows ANSI 코드 페이지: {acp}")

    base = tempfile.mkdtemp(prefix="plantimg_cv2_path_", dir=args.dir)
    try:
        rng = np.random.default_rng(0)
        rgb = rng.integers(0, 256, size=(32, 48, 3), dtype=np.uint8)
        bgr = np.ascontiguousarray(rgb[..., ::-1])
        ok, encoded = cv2.imencode(".png", bgr)
        if not ok:
            print("시험용 PNG 를 만들지 못했습니다.")
            return 2
        png_bytes = encoded.tobytes()

        ascii_dir = os.path.join(base, ASCII_DIR)
        korean_dir = os.path.join(base, KOREAN_DIR)
        os.makedirs(ascii_dir)
        os.makedirs(korean_dir)
        ascii_path = os.path.join(ascii_dir, ASCII_NAME)
        korean_path = os.path.join(korean_dir, KOREAN_NAME)
        # 시험 파일은 파이썬의 open() 으로 만듭니다(open 은 한글 경로를 그대로 다룹니다).
        for path in (ascii_path, korean_path):
            with open(path, "wb") as f:
                f.write(png_bytes)

        def describe(img):
            if img is None:
                return "None (읽지 못함)"
            same = img.shape == bgr.shape and bool(np.array_equal(img, bgr))
            return f"배열 {img.shape}, 원본과 같음 = {same}"

        print("\n[1] cv2.imread 에 경로를 직접 넣기")
        print(f"  영문 경로: {ascii_path}")
        _try("영문 경로 결과", lambda: cv2.imread(ascii_path, cv2.IMREAD_UNCHANGED), show=describe)
        print(f"  한글 경로: {korean_path}")
        _, r_korean = _try("한글 경로 결과", lambda: cv2.imread(korean_path, cv2.IMREAD_UNCHANGED), show=describe)
        imread_ok = r_korean is not None and r_korean.shape == bgr.shape and bool(np.array_equal(r_korean, bgr))

        print("\n[2] cv2.imwrite 에 한글 경로를 직접 넣기")
        out_name = "쓰기 시험 (3).png"
        out_path = os.path.join(korean_dir, out_name)
        _, w_ret = _try("cv2.imwrite 가 돌려준 값", lambda: cv2.imwrite(out_path, bgr))
        listing = sorted(os.listdir(korean_dir))
        exists = os.path.isfile(out_path)
        print(f"  그 이름의 파일이 실제로 생겼는지: {exists}")
        print(f"  폴더에 있는 파일 이름: {listing}")
        if not exists and len(listing) > 1:
            print("  (다른 이름의 파일이 생겼다면 한글이 깨진 이름으로 저장된 것입니다.)")
        imwrite_ok = bool(w_ret) and exists

        print("\n[3] plantimg 의 read_image / write_image (파이썬 open + cv2.imdecode / imencode)")
        ok_r, mine = _try("read_image(한글 경로)", lambda: read_image(korean_path), show=lambda a: f"배열 {a.shape}")
        read_ok = ok_r and bool(np.array_equal(mine, rgb))
        print(f"    -> 원본과 같음 = {read_ok}")
        mine_out = os.path.join(korean_dir, "우리 함수 (4).png")
        ok_w, _ = _try("write_image(한글 경로)", lambda: write_image(mine_out, rgb), show=lambda _r: "예외 없이 끝남")
        write_ok = ok_w and os.path.isfile(mine_out) and bool(np.array_equal(read_image(mine_out), rgb))
        print(f"    -> 그 이름으로 저장되고 다시 읽으면 같음 = {write_ok}")

        print("\n[결론]")
        print(f"  cv2.imread  한글 경로: {'성공' if imread_ok else '실패'}")
        print(f"  cv2.imwrite 한글 경로: {'성공' if imwrite_ok else '실패'}")
        print(f"  plantimg read_image / write_image 한글 경로: {'성공' if (read_ok and write_ok) else '실패'}")
        if imread_ok and imwrite_ok:
            print("  이 PC 에서는 cv2 에 한글 경로를 직접 넣어도 됩니다. 다만 Windows 에서는 설정(코드 페이지)과")
            print("  OpenCV 판에 따라 실패할 수 있으므로, 영상은 항상 plantimg.api 의 함수로 읽고 씁니다.")
        else:
            print("  이 PC 에서는 cv2 에 한글 경로를 직접 넣으면 안 됩니다. plantimg.api 의 함수로 읽고 씁니다.")
        return 0 if (read_ok and write_ok) else 1
    finally:
        shutil.rmtree(base, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
