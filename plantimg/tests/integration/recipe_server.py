"""레시피 '파일'의 설정으로 화면 서버를 띄웁니다. 시험에서만 쓰는 띄우개입니다(프로그램에는 넣지 않습니다).

쓰는 곳: tests/integration/test_app_recipe_reset_e2e.py(합치기 검증 재수정 SEAM-U1, 2026-12-10).

앱에는 아직 레시피 파일을 고르는 인자가 없어, 화면이 부르는 레시피는 settings 가 빈 기본 레시피(seed_shape)뿐입니다.
레시피 파일에 settings 가 적혀 있을 때의 화면을 보려고, 앱의 시작 코드(plantimg.app.__main__.main)는 그대로 쓰고
Session 이 받는 recipe 만 그 파일로 바꿉니다. 서버·화면 코드는 한 줄도 바꾸지 않습니다.

쓰는 법(cwd = 저장소 폴더)
    python tests/integration/recipe_server.py <레시피.json> <결과 폴더>
출력은 앱과 같습니다('PLANTIMG_URL http://127.0.0.1:<포트>/' 줄 등). 포트는 빈 포트를 고릅니다(--port 0).
"""

import os
import sys

sys.path.insert(0, os.getcwd())

import plantimg.app.session as session_module  # noqa: E402
from plantimg.app import engine  # noqa: E402


def main(argv):
    if len(argv) != 2:
        sys.stderr.write("쓰는 법: python tests/integration/recipe_server.py <레시피.json> <결과 폴더>\n")
        return 2
    recipe = engine.load_recipe(argv[0])
    base = session_module.Session

    class RecipeSession(base):
        """recipe 를 주지 않으면 그 레시피 파일을 씁니다. 나머지는 Session 그대로입니다."""

        def __init__(self, *args, **kwargs):
            kwargs.setdefault("recipe", recipe)
            super().__init__(*args, **kwargs)

    session_module.Session = RecipeSession          # main() 이 부를 때 'from .session import Session' 으로 가져갑니다
    from plantimg.app.__main__ import main as app_main

    return app_main(["--no-browser", "--port", "0", "--results", argv[1]])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
