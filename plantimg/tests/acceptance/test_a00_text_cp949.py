"""a00: 이 폴더의 문구가 한글 Windows 의 기본 인코딩(cp949)으로 출력되는지 확인합니다(검증 T-01).

한글 Windows 에서 출력을 파일이나 파이프로 받으면 기본 인코딩이 cp949 입니다. 그때 cp949 에 없는
글자(예: 반각 대시 U+2013, 빼기 기호 U+2212)를 print 하면 UnicodeEncodeError 로 멈춥니다.
print·예외·단언 문구뿐 아니라 주석과 독스트링까지 모두 cp949 로 쓸 수 있는 글자만 쓰기로 했습니다
(규칙이 단순해야 지키기 쉽기 때문입니다). plantimg 를 부르지 않습니다.

직접 확인하는 명령(생성기 점검 전체를 cp949 로 출력):

    PYTHONIOENCODING=cp949 python -m tests.acceptance.synth
"""

from __future__ import annotations

import ast
import io
import pathlib
import tokenize

HERE = pathlib.Path(__file__).resolve().parent


def _non_cp949(text):
    """text 안에서 cp949 로 바꿀 수 없는 글자들을 돌려드립니다."""
    out = []
    for ch in text:
        try:
            ch.encode("cp949")
        except UnicodeEncodeError:
            out.append(ch)
    return out


def test_폴더의_파이썬_파일은_모든_글자가_cp949_로_출력된다():
    bad = []
    for path in sorted(HERE.glob("*.py")):
        for i, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            chars = _non_cp949(line)
            if chars:
                bad.append("%s %d줄: %s" % (path.name, i, ", ".join("U+%04X" % ord(c) for c in chars)))
    assert not bad, "cp949 로 출력할 수 없는 글자가 있습니다:\n  " + "\n  ".join(bad)


def test_문자열_상수는_이스케이프를_풀어도_cp949_로_출력된다():
    # 반각 대시를 백슬래시 u 2013 처럼 이스케이프로 적으면 파일 글자 검사에 걸리지 않으므로
    # 상수를 풀어서 봅니다.
    bad = []
    for path in sorted(HERE.glob("*.py")):
        src = path.read_text(encoding="utf-8")
        for tok in tokenize.generate_tokens(io.StringIO(src).readline):
            if tok.type != tokenize.STRING:
                continue
            try:
                value = ast.literal_eval(tok.string)
            except (ValueError, SyntaxError):
                value = tok.string          # f-문자열 등은 적힌 그대로 봅니다.
            if isinstance(value, bytes):
                continue
            chars = _non_cp949(str(value))
            if chars:
                bad.append("%s %d줄: %s" % (path.name, tok.start[0], ", ".join("U+%04X" % ord(c) for c in chars)))
    assert not bad, "cp949 로 출력할 수 없는 문자열 상수가 있습니다:\n  " + "\n  ".join(bad)
