"""실행.bat·실행_도움말.txt·.gitattributes 의 약속을 정적으로 점검합니다(docs/PHASE4_PLAN.md 11장, 13장).

이 Linux 컨테이너에는 Windows 명령 창(cmd)이 없어서 실행.bat 을 실제로 돌려 보지 못합니다. 그래서 글을 읽어 봅니다.
    - 실행.bat: ASCII 만, 모든 줄 끝 CRLF, pushd "%~dp0", cd /d 없음, 여러 줄 괄호 블록 없음, 괄호 안 %변수% 펼침 없음,
      파이썬 후보 세 개(.venv → py -3 → python)를 -c "import sys" 로 차례로 돌려 봄, 못 찾으면 메모장으로 도움말,
      "%PY%" … -m plantimg.app %* 를 부르고 끝 코드가 0 이 아니면 pause, goto 의 이름표가 모두 있음.
    - 실행_도움말.txt: UTF-8 BOM, 모든 줄 끝 CRLF, 필요한 안내(3.11 이상, Add python.exe to PATH, 설치 명령, 인터넷 없는 PC).
    - .gitattributes: *.bat 과 실행_도움말.txt 를 CRLF 로 고정. git 이 있으면 git check-attr 로 실제로 걸리는지도 봅니다.
"""

import os
import re
import shutil
import subprocess

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BAT = os.path.join(ROOT, "실행.bat")
HELP = os.path.join(ROOT, "실행_도움말.txt")
GITATTRIBUTES = os.path.join(ROOT, ".gitattributes")
BOM = b"\xef\xbb\xbf"


def read_bytes(path):
    with open(path, "rb") as f:
        return f.read()


def bat_lines():
    """실행.bat 의 줄(CRLF 를 뗀 글). ASCII 밖 바이트는 test_bat_is_ascii_only 가 따로 잡으므로 여기서는 바꿔 읽습니다."""
    return read_bytes(BAT).decode("ascii", errors="replace").split("\r\n")


def code_lines():
    """주석(rem, ::)과 빈 줄을 뺀 줄: [(줄 번호, 앞뒤 빈칸을 뗀 글)]."""
    out = []
    for no, line in enumerate(bat_lines(), start=1):
        s = line.strip()
        if not s or s.startswith("::") or re.match(r"(?i)rem(\s|$)", s) or s.lower() == "@echo off":
            continue
        out.append((no, s))
    return out


def all_crlf(data):
    return data.count(b"\n") == data.count(b"\r\n") == data.count(b"\r") and data.endswith(b"\r\n")


def paren_segments(lines):
    """따옴표 밖의 괄호 안 글(따옴표 안 글 포함)을 모읍니다: ([(줄 번호, 괄호 안 글)], 줄 끝에 열린 괄호가 남은 줄 번호)."""
    segments, open_at_eol = [], []
    for no, s in lines:
        depth, quoted, buf = 0, False, []
        for ch in s:
            if ch == '"':
                quoted = not quoted
            elif not quoted and ch == "(":
                depth += 1
                if depth == 1:
                    buf = []
                    continue
            elif not quoted and ch == ")" and depth > 0:
                depth -= 1
                if depth == 0:
                    segments.append((no, "".join(buf)))
                    continue
            if depth > 0:
                buf.append(ch)
        if depth > 0:
            open_at_eol.append(no)
    return segments, open_at_eol


def dos_wildcard_regex(pattern):
    """Windows 파일 찾기의 와일드카드 규칙을 정규식으로 바꿉니다.

    '*' 는 0글자 이상, '?' 는 1글자입니다. 다만 '.' 바로 앞이나 끝에 이어진 '?' 들은 0글자까지 맞출 수 있습니다(DOS_QM).
    대소문자는 가리지 않습니다.
    """
    out, i = [], 0
    while i < len(pattern):
        ch = pattern[i]
        if ch == "?":
            j = i
            while j < len(pattern) and pattern[j] == "?":
                j += 1
            run = j - i
            if j == len(pattern) or pattern[j] == ".":
                out.append(".{0,%d}" % run)
            else:
                out.append("." * run)
            i = j
            continue
        out.append(".*" if ch == "*" else re.escape(ch))
        i += 1
    return re.compile("".join(out), re.IGNORECASE | re.S)


# ---------------------------------------------------------------------------
# 실행.bat
# ---------------------------------------------------------------------------

def test_bat_is_ascii_only():
    data = read_bytes(BAT)
    bad = sorted({b for b in data if b >= 0x80 or (b < 0x20 and b not in (0x09, 0x0A, 0x0D))})
    assert bad == [], "실행.bat 에는 ASCII 글자만 둡니다. 걸린 바이트: %r" % bad
    assert not data.startswith(BOM)


def test_bat_lines_end_with_crlf():
    assert all_crlf(read_bytes(BAT)), "실행.bat 의 모든 줄 끝은 CRLF 여야 합니다."


def test_bat_goes_to_its_own_folder_with_pushd():
    lines = [s for _, s in code_lines()]
    assert 'pushd "%~dp0"' in lines
    first_python = min(i for i, s in enumerate(lines) if '-c "import sys"' in s)
    assert lines.index('pushd "%~dp0"') < first_python
    assert any(re.fullmatch(r"(?i)popd", s) for s in lines)


def test_bat_has_no_cd_d():
    text = "\n".join(s for _, s in code_lines())
    assert not re.search(r"(?i)\b(?:cd|chdir)\s+/d\b", text)


def test_bat_has_no_parenthesized_blocks():
    _, open_at_eol = paren_segments(code_lines())
    assert open_at_eol == [], "여러 줄 괄호 블록 대신 goto 로 나눕니다. 줄: %r" % open_at_eol
    assert not any(re.match(r"(?i)\)?\s*else\b", s) for _, s in code_lines())


def test_bat_does_not_expand_variables_inside_parentheses():
    segments, _ = paren_segments(code_lines())
    bad = [(no, seg) for no, seg in segments if "%" in seg.replace("%%", "")]
    assert bad == [], "괄호 안에서 %%변수%%를 펼치지 않습니다: %r" % bad


def test_paren_scanner_finds_blocks_and_expansions():
    lines = [(1, 'if exist "%~dp0x" ('), (2, "echo a"), (3, ")"),
             (4, 'for %%F in ("%CD%\\*.txt") do echo %%F'), (5, 'echo "(not a block)"')]
    segments, open_at_eol = paren_segments(lines)
    assert open_at_eol == [1]
    assert [no for no, seg in segments if "%" in seg.replace("%%", "")] == [4]


def test_bat_tries_three_pythons_in_order():
    lines = [s for _, s in code_lines()]
    tries = [i for i, s in enumerate(lines) if '-c "import sys"' in s]
    assert len(tries) == 3
    assert lines[tries[0]].startswith('".venv\\Scripts\\python.exe" -c "import sys"')
    assert re.match(r'(?i)py -3 -c "import sys"', lines[tries[1]])
    assert re.match(r'(?i)python -c "import sys"', lines[tries[2]])
    for i in tries:
        # 후보를 돌린 바로 다음 줄에서 끝 코드를 봅니다(Store 의 가짜 python 은 9009 로 끝남).
        # 입력은 nul 에서 받습니다. 설치를 묻는 후보가 보이지 않는 채로 기다리지 않게 하려는 것입니다.
        assert "<nul >nul 2>&1" in lines[i], lines[i]
        assert re.match(r"(?i)if\s+(?:%ERRORLEVEL%\s+NEQ\s+0|errorlevel\s+1)\s+goto\s+\w+", lines[i + 1]), lines[i + 1]


def test_bat_runs_the_app_module_with_found_python():
    lines = [s for _, s in code_lines()]
    calls = [i for i, s in enumerate(lines) if "-m plantimg.app" in s]
    assert len(calls) == 1
    call = lines[calls[0]]
    assert call.startswith('"%PY%" ') and call.endswith("-m plantimg.app %*"), call


def test_bat_pauses_when_exit_code_is_not_zero():
    lines = [s for _, s in code_lines()]
    i = next(i for i, s in enumerate(lines) if "-m plantimg.app" in s)
    assert lines[i + 1] == 'set "CODE=%ERRORLEVEL%"'
    rest = lines[i + 2:]
    end = next(k for k, s in enumerate(rest) if re.search(r"(?i)exit /b %CODE%", s))
    between = rest[:end]
    skip = next(k for k, s in enumerate(between) if re.fullmatch(r'(?i)if "%CODE%"=="0" goto (\w+)', s))
    label = re.fullmatch(r'(?i)if "%CODE%"=="0" goto (\w+)', between[skip]).group(1)
    after = between[skip + 1:]
    assert "pause" in [s.lower() for s in after[:after.index(":" + label)]]


def test_bat_opens_help_in_notepad_when_no_python():
    lines = [s for _, s in code_lines()]
    opener = [s for s in lines if re.search(r"(?i)\bnotepad(?:\.exe)?\s+\"", s)]
    assert len(opener) == 1, opener
    m = re.match(r'(?i)for %%F in \("([^"]+)"\) do start "" notepad(?:\.exe)? "%%~fF"$', opener[0])
    assert m, opener[0]
    # ASCII 만 쓸 수 있어 도움말 이름을 와일드카드로 찾습니다. 이 폴더에서 도움말 하나만 걸려야 합니다.
    pat = dos_wildcard_regex(m.group(1))
    hits = sorted(n for n in os.listdir(ROOT) if os.path.isfile(os.path.join(ROOT, n)) and pat.fullmatch(n))
    assert hits == [os.path.basename(HELP)]


def test_dos_wildcard_rule():
    pat = dos_wildcard_regex("??_???.txt")
    assert pat.fullmatch("실행_도움말.txt") and pat.fullmatch("ab_c.TXT") and pat.fullmatch("ab_.txt")
    assert not pat.fullmatch("requirements.txt") and not pat.fullmatch("a_bcd.txt") and not pat.fullmatch("ab_cdef.txt")


def test_bat_goto_targets_exist():
    lines = [s for _, s in code_lines()]
    labels = [s[1:].lower() for s in lines if s.startswith(":")]
    assert len(labels) == len(set(labels)), labels
    targets = re.findall(r"(?i)\bgoto\s+:?(\w+)", "\n".join(lines))
    missing = sorted({t.lower() for t in targets} - set(labels) - {"eof"})
    assert missing == [], missing


def test_bat_keeps_delayed_expansion_off():
    text = read_bytes(BAT).decode("ascii", errors="replace")
    assert "EnableDelayedExpansion" not in text
    assert "DisableDelayedExpansion" in text


# ---------------------------------------------------------------------------
# 실행_도움말.txt
# ---------------------------------------------------------------------------

def test_help_has_bom_and_crlf():
    data = read_bytes(HELP)
    assert data.startswith(BOM)
    assert all_crlf(data), "실행_도움말.txt 의 모든 줄 끝은 CRLF 여야 합니다."
    data[len(BOM):].decode("utf-8")


def test_help_tells_what_to_do():
    text = read_bytes(HELP)[len(BOM):].decode("utf-8")
    for needed in ("3.11", "Add python.exe to PATH", "pip install -r requirements.txt",
                   "pip download -r requirements.txt", "--no-index", "--find-links", "실행.bat"):
        assert needed in text, needed
    assert os.path.isfile(os.path.join(ROOT, "requirements.txt"))


def test_help_has_no_exclamation_or_emoji():
    text = read_bytes(HELP)[len(BOM):].decode("utf-8")
    assert "!" not in text
    assert not re.search("[☀-➿\U0001f000-\U0001faff]", text)


# ---------------------------------------------------------------------------
# .gitattributes
# ---------------------------------------------------------------------------

def test_gitattributes_pins_crlf():
    with open(GITATTRIBUTES, encoding="utf-8") as f:
        rules = [line.split() for line in f if line.strip() and not line.lstrip().startswith("#")]
    assert ["*.bat", "text", "eol=crlf"] in rules
    assert [os.path.basename(HELP), "text", "eol=crlf"] in rules


def test_git_applies_crlf_attributes():
    git = shutil.which("git")
    if git is None:
        pytest.skip("git 이 없어 건너뜁니다.")
    names = [os.path.basename(BAT), os.path.basename(HELP)]
    try:
        out = subprocess.run([git, "check-attr", "-z", "eol", "--"] + names, cwd=ROOT,
                             capture_output=True, timeout=30)
    except (OSError, subprocess.SubprocessError) as e:
        pytest.skip("git 을 부르지 못해 건너뜁니다: %s" % e)
    if out.returncode != 0:
        pytest.skip("git 저장소 안이 아니어서 건너뜁니다.")
    parts = out.stdout.decode("utf-8").split("\0")
    got = {parts[i]: parts[i + 2] for i in range(0, len(parts) - 2, 3)}
    assert got == {n: "crlf" for n in names}, got
