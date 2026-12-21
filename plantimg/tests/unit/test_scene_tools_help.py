"""검증 재수정 N5(Phase 7): 합성 장면 도구에 '--help' 나 '-h' 를 주면 그 이름의 폴더를 만들지 않고 쓰는 법만 적습니다.
(저장소 뿌리에 '--help/' 폴더가 생겨 있던 일: tools/phase5_scenes.py 가 첫 인자를 폴더로 받았습니다.)"""

import importlib.util
import os

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _tool(name):
    spec = importlib.util.spec_from_file_location("_scene_tool_" + name, os.path.join(ROOT, "tools", name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.mark.parametrize("name", ["phase5_scenes", "phase6_scenes"])
@pytest.mark.parametrize("flag", ["--help", "-h"])
def test_도움말_인자는_폴더를_만들지_않는다(tmp_path, monkeypatch, capsys, name, flag):
    monkeypatch.chdir(tmp_path)
    rc = _tool(name).main([flag])
    assert rc == 0
    assert os.listdir(tmp_path) == []
    out = capsys.readouterr()
    assert "쓰는 법" in out.out + out.err


@pytest.mark.parametrize("name", ["phase5_scenes", "phase6_scenes"])
def test_모르는_선택_인자는_종료_2(tmp_path, monkeypatch, name):
    monkeypatch.chdir(tmp_path)
    assert _tool(name).main(["--모름"]) == 2
    assert os.listdir(tmp_path) == []
