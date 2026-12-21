"""카메라 사진의 EXIF dpi(Phase 9b F1, GrainShape 대조 보고서 9장 F1)의 시험.

설계(설명서 갈래 G F1, 주 작업자 결정)
- EXIF 에 카메라 제조사·모델(Make 271·Model 272)이 있는 사진의 EXIF dpi 는 '카메라가 적은 값'입니다. 실제 크기와
  관계없습니다(GrainShape: OLYMPUS TG-6, EXIF 314 dpi, 실제의 약 8.9 배).
- 이 구현은 제조사·모델에 더해 Exif IFD 의 촬영 정보(노출 시간·조리개·ISO·초점 거리) 하나를 함께 봅니다. 스캐너 프로그램도
  EXIF 에 제조사·모델(스캐너 이름)을 적을 수 있는데, 그 dpi 는 실제 스캔 해상도이기 때문입니다(스캐너는 촬영 정보를 적지
  않음). 그래서 '제조사·모델만 있고 촬영 정보가 없는 EXIF'는 카메라로 보지 않는 장면을 함께 시험합니다.
- (가) 축척이 없을 때의 EXIF 후보 '알림'(exif_dpi): 'EXIF에 적힌 dpi(N)는 카메라가 적은 값이라 실제 크기와
  관계없습니다.' / 할 일 '사진 속 자나 크기를 아는 기준물로 [자로 정하기]를 해 주십시오.'(스캐너 사진의 글은 그대로).
  설명서의 두 문장('EXIF에 적힌 dpi는 N입니다. 카메라가 적은 dpi는 …')을 Phase 9b 합치기에서 한 문장으로 합쳤습니다.
  화면은 짧은 글 없는 글이 할 일까지 세 문장 이상이면 첫 문장만 보여(Phase 8 P8-12) 카메라 문장과 할 일이 [자세히] 안에
  숨었기 때문입니다(docs/DECISIONS.md 2026-12-21 Phase 9b).
- (나) 화면의 'EXIF 후보 … [이 값 쓰기]' 줄은 카메라 사진이면 접는 칸 안으로(이 파일은 정적 구조와 함수 동작만, 화면
  흐름은 tests/integration/test_app_exif_camera_e2e.py).
- (다) 카메라 사진의 EXIF dpi 를 축척으로 쓴 동안 '주의'(exif_dpi_camera, level warning, banner 있음: 화면과 QA 그림,
  분석 조건의 '축척 주의'). 72·96 dpi 의 dpi_default 는 이 주의가 대신합니다.
- 카메라의 EXIF dpi 는 용지 축척과 견주지 않습니다('EXIF dpi와 맞음'·paper_exif_dpi 없음). 스캐너 EXIF 는 Phase 9 재수정
  V1-01 그대로입니다(test_scale_paper.py 가 그대로 지킴).
- 결과 수치는 그대로: 같은 mm/px 면 행이 같습니다(카메라 EXIF 로 정한 축척 = 같은 dpi 를 손으로 넣은 축척).

사진은 모두 이 시험이 만드는 합성 사진(tools/phase7_scenes 의 낟알 사진과 Pillow 로 만든 EXIF 조각)입니다. 실제 사진이
아닙니다. 기대 글은 설명서 F1 (가)·(다)의 꼴을 그대로 옮긴 것입니다.
"""

import hashlib
import json
import os
import struct
import sys

import numpy as np
import pytest
from PIL import ExifTags, Image

from plantimg import io as IO
from plantimg.api import read_image, write_image
from plantimg.app import session as SS
from plantimg.app.session import build_scale, initial_scale, scale_warnings

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from test_app_api import Api, make_app  # noqa: E402

OLYMPUS = "OLYMPUS CORPORATION TG-6"
CAMERA_TEXT = "카메라가 적은 dpi는 실제 크기와 관계없습니다."
CAMERA_ADVICE = "사진 속 자나 크기를 아는 기준물로 [자로 정하기]를 해 주십시오."
CANDIDATE_TEXT = "EXIF에 적힌 dpi(%s)는 카메라가 적은 값이라 실제 크기와 관계없습니다."   # (가) 알림, Phase 9b 합치기
CAMERA_BANNER = "카메라가 적은 dpi를 축척으로 썼습니다"
A4_SOURCE = "A4 용지 가정(210 × 297 mm)"


# ---------------------------------------------------------------------------
# 합성 사진
# ---------------------------------------------------------------------------

def exif_bytes(dpi=314.0, make="OLYMPUS CORPORATION    ", model="TG-6            ", capture=(33434, 33437),
               other=()):
    """Pillow 로 만든 EXIF 조각('Exif\\0\\0' + TIFF 구조). make·model 이 None 이면 넣지 않습니다. capture 는 Exif IFD 에 넣을
    촬영 정보 태그(33434 노출 시간, 33437 조리개, 34855 ISO, 37386 초점 거리), other 는 촬영 정보가 아닌 Exif IFD 태그."""
    ex = Image.Exif()
    if make is not None:
        ex[271] = make
    if model is not None:
        ex[272] = model
    if dpi is not None:
        ex[282] = float(dpi)
        ex[283] = float(dpi)
        ex[296] = 2
    values = {33434: 1 / 125, 33437: 4.0, 34855: 100, 37386: 4.5, 40961: 1, 41986: 0}
    if capture or other:
        sub = ex.get_ifd(ExifTags.IFD.Exif)
        for tag in tuple(capture) + tuple(other):
            sub[tag] = values[tag]
    data = ex.tobytes()
    assert data[:6] == b"Exif\x00\x00"
    return data


def put_exif(path, payload):
    """write_image 로 쓴 JPEG 의 JFIF 조각 뒤에 APP1(EXIF) 조각을 넣습니다(test_app_review_fixes.jpeg_with_exif_dpi 와 같은 꼴)."""
    with open(path, "rb") as f:
        data = f.read()
    assert data[:2] == b"\xff\xd8"
    seg = b"\xff\xe1" + struct.pack(">H", len(payload) + 2) + payload
    pos = 2
    if data[2:4] == b"\xff\xe0":
        pos = 4 + struct.unpack(">H", data[4:6])[0]
    with open(path, "wb") as f:
        f.write(data[:pos] + seg + data[pos:])


def _scenes():
    import batch_scenes as S
    return S._tool("phase7_scenes")


def camera_jpeg(folder, name, size_hw=(300, 400), index=1, no_exif=False, **exif):
    """합성 낟알 사진을 JPEG 로 쓰고 EXIF 조각을 넣습니다. 기본은 카메라(OLYMPUS TG-6, 314 dpi, 촬영 정보 있음).
    no_exif 이면 EXIF 조각을 넣지 않습니다."""
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, name)
    write_image(path, _scenes().grain_photo(index, size=size_hw))
    if not no_exif:
        put_exif(path, exif_bytes(**exif))
    return path


def raw_exif_pointer(offset):
    """제조사·모델(글)과 Exif IFD 위치(offset)만 적은 EXIF 조각을 손으로 만듭니다(Pillow 는 틀린 위치를 쓰지 못함)."""
    entries = [(271, 2, 3, b"Mk\x00\x00"), (272, 2, 3, b"Md\x00\x00"), (34665, 4, 1, struct.pack(">I", offset))]
    ifd = (struct.pack(">H", len(entries)) + b"".join(struct.pack(">HHI", t, ty, c) + v for t, ty, c, v in entries)
           + struct.pack(">I", 0))
    return b"Exif\x00\x00" + b"MM\x00*" + struct.pack(">I", 8) + ifd


def sha(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def fi(exif=None, camera=None, dpi=None, size=(400, 300)):
    """file_info(Session._read_resolution 과 같은 꼴, JPEG). exif 는 EXIF dpi, camera 는 카메라 글."""
    res = {"dpi": (float(dpi), float(dpi)) if dpi is not None else None, "format": "JPEG",
           "source": "JPEG JFIF 밀도" if dpi is not None else "", "raw": None, "raw_unit": None, "note": "",
           "exif_dpi": (float(exif), float(exif)) if exif is not None else None}
    return SS._file_info(res, list(size) if size is not None else None, camera)


def codes(warns):
    return [w["code"] for w in warns]


def banner_rules(text):
    assert 0 < len(text) <= 40 and "!" not in text and not text.startswith("주의"), text
    text.encode("cp949")


# ---------------------------------------------------------------------------
# plantimg.io: 파일 정보의 exif_camera(읽기만)
# ---------------------------------------------------------------------------

def test_io_카메라_EXIF_는_제조사_모델(tmp_path):
    path = camera_jpeg(str(tmp_path / "사진 (카메라)"), "낟알 1.jpg")
    before = sha(path)
    assert IO.read_exif_camera(path) == OLYMPUS                   # 빈칸으로 채운 꼬리는 뺍니다
    rgb, info = IO.read_image_with_info(path)
    assert info["exif_camera"] == OLYMPUS
    assert rgb.shape == (300, 400, 3)
    assert sha(path) == before                                  # 원본은 읽기만 합니다


@pytest.mark.parametrize("capture", [(33434,), (33437,), (34855,), (37386,), (33434, 33437, 34855, 37386)])
def test_io_촬영_정보_태그_하나면_카메라(tmp_path, capture):
    path = camera_jpeg(str(tmp_path), "a.jpg", capture=capture)
    assert IO.read_exif_camera(path) == OLYMPUS


@pytest.mark.parametrize("kw", [
    {"make": "EPSON", "model": "Perfection V850", "dpi": 600, "capture": ()},                  # 스캐너처럼: 촬영 정보 없음
    {"make": "EPSON", "model": "Perfection V850", "dpi": 600, "capture": (), "other": (40961, 41986)},  # Exif IFD 는 있음
    {"make": None, "model": None, "dpi": 314, "capture": (33434, 33437)},                     # 제조사·모델 없음
    {"make": None, "model": None, "dpi": 72, "capture": ()},                                  # EXIF dpi 만
    {"make": "   ", "model": "", "dpi": 314, "capture": (33434,)},                            # 빈 글
])
def test_io_카메라가_아닌_EXIF_는_None(tmp_path, kw):
    path = camera_jpeg(str(tmp_path), "b.jpg", **kw)
    assert IO.read_exif_camera(path) is None
    assert IO.read_image_with_info(path)[1]["exif_camera"] is None


@pytest.mark.parametrize("make, model, want", [
    ("Canon", "Canon EOS R5", "Canon EOS R5"),                 # 모델이 제조사로 시작하면 모델만
    ("NIKON CORPORATION", "NIKON D850", "NIKON CORPORATION NIKON D850"),
    ("samsung", "SM-S911N", "samsung SM-S911N"),
    ("Apple", None, "Apple"),
    (None, "TG-6", "TG-6"),
    ("A\x01B", "C\tD", "AB C D"),                              # 제어 글자는 빼고 빈칸은 하나로
])
def test_io_카메라_이름_꼴(tmp_path, make, model, want):
    path = camera_jpeg(str(tmp_path), "c.jpg", make=make, model=model)
    assert IO.read_exif_camera(path) == want


def test_io_카메라_이름은_80자에서_자름(tmp_path):
    path = camera_jpeg(str(tmp_path), "d.jpg", make="M" * 60, model="X" * 60)
    got = IO.read_exif_camera(path)
    assert got == ("M" * 60 + " " + "X" * 19) and len(got) == IO.EXIF_CAMERA_MAX_CHARS


def test_io_PNG_eXIf_도_읽음(tmp_path):
    path = str(tmp_path / "카메라.png")
    Image.new("RGB", (40, 30), (20, 40, 60)).save(path, exif=exif_bytes())
    with open(path, "rb") as f:
        assert b"eXIf" in f.read()
    assert IO.read_exif_camera(path) == OLYMPUS
    assert IO.read_image_with_info(path)[1]["exif_camera"] == OLYMPUS


def test_io_TIFF_BMP_없는_파일_깨진_EXIF_는_None_이고_예외_없음(tmp_path):
    rgb = np.full((20, 30, 3), 90, np.uint8)
    for ext in (".tif", ".bmp", ".png", ".jpg"):
        p = str(tmp_path / ("plain" + ext))
        write_image(p, rgb)
        assert IO.read_exif_camera(p) is None, ext
        assert IO.read_image_with_info(p)[1]["exif_camera"] is None, ext
    assert IO.read_exif_camera(str(tmp_path / "없는 파일.jpg")) is None
    assert IO.read_exif_camera(str(tmp_path)) is None                       # 폴더
    broken = str(tmp_path / "깨진 EXIF.jpg")
    write_image(broken, rgb)
    put_exif(broken, b"Exif\x00\x00" + b"MM\x00*\x00\x00\x00\x08\xff\xff")   # 태그 수가 비정상
    assert IO.read_exif_camera(broken) is None
    assert read_image(broken).shape == (20, 30, 3)                          # 사진 읽기는 그대로
    pointer = str(tmp_path / "Exif IFD 가 밖을 가리킴.jpg")
    write_image(pointer, rgb)
    put_exif(pointer, raw_exif_pointer(999999))
    assert IO.read_exif_camera(pointer) is None
    inside = str(tmp_path / "Exif IFD 가 머리를 가리킴.jpg")             # 태그 수 자리에 'MM'(19789 > 상한)
    write_image(inside, rgb)
    put_exif(inside, raw_exif_pointer(0))
    assert IO.read_exif_camera(inside) is None


# ---------------------------------------------------------------------------
# (가) 축척이 없을 때의 EXIF 후보 '알림'
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("dpi, shown", [(314, "314"), (300, "300"), (72, "72"), (96, "96"), (314.5, "314.5")])
def test_가_카메라_EXIF_후보_알림은_카메라_글(dpi, shown):
    s = initial_scale(fi(exif=dpi, camera=OLYMPUS))
    assert s["method"] == "none" and s["file"]["exif_camera"] == OLYMPUS
    warns = scale_warnings(s)
    assert codes(warns) == ["no_scale", "exif_dpi"]
    w = warns[1]
    assert w["message"] == CANDIDATE_TEXT % shown              # 한 문장(할 일까지 두 문장이라 화면에서 접히지 않음)
    assert w["advice"] == CAMERA_ADVICE                       # 72·96 기본값 안내도 카메라 글이 대신합니다
    assert (w["level"], w["kind"], w["banner"]) == ("info", "알림", "")
    assert w["details"] == {"exif_dpi": (float(dpi), float(dpi)), "exif_camera": OLYMPUS}
    for text in (w["message"], w["advice"]):
        assert "!" not in text
        text.encode("cp949")


@pytest.mark.parametrize("dpi, advice", [(314, SS.EXIF_DPI_ADVICE), (72, SS.EXIF_DPI_DEFAULT_ADVICE)])
def test_가_스캐너_EXIF_후보_알림은_그대로(dpi, advice):
    s = initial_scale(fi(exif=dpi))
    assert "exif_camera" not in s["file"]                     # 카메라가 아니면 키가 없습니다(파일 정보·기록이 예전 그대로)
    (w,) = [w for w in scale_warnings(s) if w["code"] == "exif_dpi"]
    assert w["message"] == "EXIF에 적힌 dpi는 %d입니다." % dpi and w["advice"] == advice
    assert w["details"] == {"exif_dpi": (float(dpi), float(dpi))}


@pytest.mark.parametrize("value", ["키 없음", None, "", "   ", 5])
def test_가_exif_camera_가_없거나_빈_글이면_스캐너로_봄(value):
    info = fi(exif=314)
    assert "exif_camera" not in info
    if value != "키 없음":
        info["exif_camera"] = value
    s = initial_scale(info)
    (w,) = [w for w in scale_warnings(s) if w["code"] == "exif_dpi"]
    assert w["message"] == "EXIF에 적힌 dpi는 314입니다." and w["advice"] == SS.EXIF_DPI_ADVICE
    assert SS.camera_warnings(build_scale({"method": "dpi", "from": "exif"}, info)) == []


# ---------------------------------------------------------------------------
# (다) 카메라의 EXIF dpi 를 축척으로 쓴 동안의 '주의'
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("dpi", [314, 72, 96, 600])
def test_다_카메라_EXIF_dpi_를_쓰면_주의(dpi):
    s = build_scale({"method": "dpi", "from": "exif"}, fi(exif=dpi, camera=OLYMPUS))
    assert s["from"] == "exif" and s["mm_per_px"] == pytest.approx(25.4 / dpi, rel=1e-12)   # 값은 그대로 씁니다
    warns = scale_warnings(s)
    assert codes(warns) == ["exif_dpi_camera"]                 # 72·96 의 dpi_default 는 이 주의가 대신합니다
    w = warns[0]
    assert w["message"] == "EXIF에 적힌 dpi(%d)로 축척을 정했습니다. %s" % (dpi, CAMERA_TEXT)
    assert w["advice"] == CAMERA_ADVICE
    assert (w["level"], w["kind"], w["banner"]) == ("warning", "주의", CAMERA_BANNER)
    assert w["details"] == {"dpi": float(dpi), "exif_camera": OLYMPUS}
    banner_rules(w["banner"])
    for text in (w["message"], w["advice"]):
        assert "!" not in text
        text.encode("cp949")


def test_다_다른_축척으로_바꾸면_주의가_없어짐():
    info = fi(exif=314, camera=OLYMPUS)
    for body in ({"method": "dpi", "dpi": 314}, {"method": "points", "points": [[0, 0], [100, 0]], "real_length_mm": 10},
                 {"method": "none"}):
        s = build_scale(body, info)
        assert "exif_dpi_camera" not in codes(scale_warnings(s)), body
        assert SS.camera_warnings(s) == []


def test_다_스캐너_EXIF_를_쓰면_예전대로():
    dpi = 72
    s = build_scale({"method": "dpi", "from": "exif"}, fi(exif=dpi))
    assert codes(scale_warnings(s)) == ["dpi_default"]
    assert scale_warnings(build_scale({"method": "dpi", "from": "exif"}, fi(exif=314))) == []
    assert "exif_camera" not in s["file"]
    assert SS._scale_record(s) == s and "warnings" not in SS._scale_record(s)     # 기록도 예전과 같습니다


def test_다_분석_조건_기록에_주의를_남김():
    s = build_scale({"method": "dpi", "from": "exif"}, fi(exif=314, camera=OLYMPUS))
    rec = SS._scale_record(s)
    assert rec["warnings"] == [{"code": "exif_dpi_camera",
                                "message": "EXIF에 적힌 dpi(314)로 축척을 정했습니다. " + CAMERA_TEXT}]
    assert rec["mm_per_px"] == s["mm_per_px"] and rec["file"]["exif_camera"] == OLYMPUS
    assert "warnings" not in s                                  # 축척 자체는 고치지 않습니다


def test_다_QA_그림_주의_줄():
    import plantimg.export as EX
    assert set(EX.SCALE_QA_BANNERS) == {"paper_dpi", "paper_ratio"}       # 용지 주의 목록은 그대로
    assert EX.EXIF_QA_BANNERS == {"exif_dpi_camera": CAMERA_BANNER} and SS.EXIF_CAMERA_USED_BANNER == CAMERA_BANNER
    banner_rules(EX.EXIF_QA_BANNERS["exif_dpi_camera"])
    s = build_scale({"method": "dpi", "from": "exif"}, fi(exif=314, camera=OLYMPUS))
    it = {"result": {"warnings": [{"code": "x", "banner": "결과 경고"}]}, "scale": SS._scale_record(s)}
    assert EX._qa_banner(it) == [CAMERA_BANNER, "결과 경고"]
    plain = build_scale({"method": "dpi", "from": "exif"}, fi(exif=314))
    assert EX._qa_banner({"result": {"warnings": []}, "scale": SS._scale_record(plain)}) is None
    rows = dict((k, v) for k, v in EX._scale_rows(SS._scale_record(s), "mm", s["mm_per_px"]))
    assert rows["축척 주의"] == "EXIF에 적힌 dpi(314)로 축척을 정했습니다. " + CAMERA_TEXT
    assert "축척 주의" not in dict(EX._scale_rows(SS._scale_record(plain), "mm", plain["mm_per_px"]))


def test_다_rebase_는_새_파일의_카메라를_봄():
    old = fi(exif=314, camera=OLYMPUS)
    s = build_scale({"method": "dpi", "from": "exif"}, old)
    again = SS._rebase_scale(s, old, fi(exif=300, camera=OLYMPUS))
    assert again["from"] == "exif" and again["mm_per_px"] == pytest.approx(25.4 / 300)
    assert codes(scale_warnings(again)) == ["exif_dpi_camera"]
    scanner = SS._rebase_scale(s, old, fi(exif=300))                       # 새 파일은 스캐너 EXIF
    assert scanner["from"] == "exif" and scale_warnings(scanner) == []
    gone = SS._rebase_scale(s, old, fi(camera=OLYMPUS))                    # 새 파일에 EXIF dpi 없음 → 처음 축척(없음)
    assert gone["method"] == "none" and "exif_dpi_camera" not in codes(scale_warnings(gone))


# ---------------------------------------------------------------------------
# 용지 축척과의 관계(Phase 9 재수정 V1-01 은 스캐너 EXIF 에만)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("exif", [50.8, 300.0, 72.0])
def test_카메라_EXIF_는_용지_축척과_견주지_않음(exif):
    cam = initial_scale(fi(exif=exif, camera=OLYMPUS, size=(420, 594)))
    assert cam["method"] == "paper" and cam["source"] == A4_SOURCE              # 'EXIF dpi와 맞음' 없음
    assert scale_warnings(cam) == [] and SS.paper_notices(cam) == []
    scan = initial_scale(fi(exif=exif, size=(420, 594)))                       # 스캐너 EXIF 는 예전대로
    if exif == 50.8:
        assert scan["source"] == A4_SOURCE + " · EXIF dpi와 맞음" and scale_warnings(scan) == []
    else:
        assert codes(scale_warnings(scan)) == ["paper_exif_dpi"]
    put = build_scale({"method": "paper", "paper_mm": [210, 297]}, fi(exif=exif, camera=OLYMPUS, size=(420, 594)))
    assert put["source"] == A4_SOURCE and scale_warnings(put) == []


# ---------------------------------------------------------------------------
# 화면 서버(시험 클라이언트): 서버가 주는 값, 알림·주의, 내보내기(QA 그림·분석 조건), 결과 rows 그대로
# ---------------------------------------------------------------------------

@pytest.fixture
def api(tmp_path):
    client = Api(make_app(tmp_path))
    yield client
    client.session.close()


def put_scale(api, image_id, body):
    body = dict(body, base_version=api.version(image_id))
    return api.put("/api/images/%s/scale" % image_id, body)


def test_화면_카메라_사진을_열면_카메라_알림과_서버_값(api, tmp_path):
    folder = str(tmp_path / "카메라 사진 (합성)")
    cam = camera_jpeg(folder, "낟알 (TG-6).jpg")
    scan = camera_jpeg(folder, "스캐너 EXIF.jpg", make="EPSON", model="Perfection V850", dpi=600, capture=(), index=2)
    before = {p: sha(p) for p in (cam, scan)}
    ic, iscan = api.open(cam, scan)
    info = api.info(ic)
    f = info["scale"]["file"]
    assert f["format"] == "JPEG" and f["dpi"] is None and f["exif_dpi"] == [314.0, 314.0]
    assert f["exif_camera"] == OLYMPUS
    assert info["scale"]["method"] == "none"
    (w,) = [w for w in info["scale_warnings"] if w["code"] == "exif_dpi"]
    assert w["message"] == CANDIDATE_TEXT % "314" and w["advice"] == CAMERA_ADVICE
    assert any(x["code"] == "exif_dpi" and x["advice"] == CAMERA_ADVICE for x in info["warnings"])
    other = api.info(iscan)
    assert "exif_camera" not in other["scale"]["file"]                  # 카메라가 아니면 키가 없습니다
    (n,) = [w for w in other["scale_warnings"] if w["code"] == "exif_dpi"]
    assert n["message"] == "EXIF에 적힌 dpi는 600입니다." and n["advice"] == SS.EXIF_DPI_ADVICE
    # 읽은 뒤에도 같은 값(읽기는 파일 정보를 바꾸지 않음)
    api.load(ic)
    assert api.info(ic)["scale"]["file"]["exif_camera"] == OLYMPUS
    assert {p: sha(p) for p in (cam, scan)} == before


def test_화면_카메라_EXIF_를_쓰면_주의와_QA_그림과_분석_조건(api, tmp_path, monkeypatch):
    import plantimg.export as EX
    seen = []
    real = EX.draw_qa

    def spy(*args, **kwargs):
        seen.append(kwargs.get("banner"))
        return real(*args, **kwargs)

    monkeypatch.setattr(EX, "draw_qa", spy)
    folder = str(tmp_path / "카메라 사진 (합성)")
    cam = camera_jpeg(folder, "가 카메라.jpg")
    same = camera_jpeg(folder, "나 같은 낟알 (EXIF 없음).jpg", no_exif=True)
    before = {p: sha(p) for p in (cam, same)}
    ic, isame = api.open(cam, same)
    for i in (ic, isame):
        api.load(i)
    r = put_scale(api, ic, {"method": "dpi", "from": "exif"})              # 'EXIF 후보' 옆 [이 값 쓰기]
    assert r.status_code == 200, r.get_json()
    body = r.get_json()
    assert body["scale"]["from"] == "exif" and body["scale"]["mm_per_px"] == pytest.approx(25.4 / 314, rel=1e-12)
    assert codes(body["warnings"]) == ["exif_dpi_camera"]
    info = api.info(ic)
    (w,) = info["scale_warnings"]
    assert (w["code"], w["kind"], w["banner"]) == ("exif_dpi_camera", "주의", CAMERA_BANNER)
    # 같은 dpi 를 손으로 넣은 사진과 결과 rows 가 같습니다(결과 수치는 그대로)
    assert put_scale(api, isame, {"method": "dpi", "dpi": 314}).status_code == 200
    assert api.info(isame)["scale_warnings"] == []
    api.analyze(ic)
    api.analyze(isame)
    ra, rb = api.result(ic), api.result(isame)
    assert ra["rows"] == rb["rows"] and len(ra["rows"]) > 0
    out = api.done(api.post("/api/export"))
    assert seen[0][0] == CAMERA_BANNER and CAMERA_BANNER not in (seen[1] or [])
    with open(os.path.join(out["folder"], "분석조건.json"), encoding="utf-8") as f:
        record = json.load(f)
    by_name = {im["name"]: im["scale"] for im in record["images"]}
    sc = by_name["가 카메라.jpg"]
    assert sc["warnings"] == [{"code": "exif_dpi_camera",
                               "message": "EXIF에 적힌 dpi(314)로 축척을 정했습니다. " + CAMERA_TEXT}]
    assert sc["file"]["exif_camera"] == OLYMPUS
    assert "warnings" not in by_name["나 같은 낟알 (EXIF 없음).jpg"]
    from openpyxl import load_workbook
    wb = load_workbook(os.path.join(out["folder"], "개체별_결과.xlsx"))
    got = {(r[0], r[1]): r[2] for r in list(wb.worksheets[2].iter_rows(values_only=True))[1:] if r and r[1]}
    assert got[("가 카메라.jpg", "축척 주의")] == sc["warnings"][0]["message"]
    assert ("나 같은 낟알 (EXIF 없음).jpg", "축척 주의") not in got
    # 결과표에는 주의를 넣지 않습니다
    with open(os.path.join(out["folder"], "개체별_결과.csv"), encoding="utf-8-sig") as f:
        head = f.readline()
    assert "주의" not in head and "카메라" not in head
    assert {p: sha(p) for p in (cam, same)} == before


def test_화면_같은_폴더에_적용하면_옮겨_받은_사진에도_주의(api, tmp_path):
    folder = str(tmp_path / "카메라 폴더")
    a = camera_jpeg(folder, "가.jpg")
    b = camera_jpeg(folder, "나.jpg", index=2)
    c = camera_jpeg(folder, "다 EXIF 없음.jpg", no_exif=True, index=3)
    ia, ib, ic = api.open(a, b, c)
    assert put_scale(api, ia, {"method": "dpi", "from": "exif"}).status_code == 200
    r = api.post("/api/images/%s/scale/apply-folder" % ia, {"base_version": api.version(ia)})
    assert r.status_code == 200 and r.get_json()["applied"] == 2, r.get_json()
    for i in (ib, ic):
        s = api.info(i)["scale"]
        assert s["from"] == "folder" and s["exif_camera"] == OLYMPUS and s["mm_per_px"] == pytest.approx(25.4 / 314)
        assert codes(api.info(i)["scale_warnings"]) == ["exif_dpi_camera"]
    # 옮겨 받은 사진에서 자로 정하면 주의가 없어집니다
    r = put_scale(api, ic, {"method": "points", "points": [[0, 0], [100, 0]], "real_length_mm": 10})
    assert r.status_code == 200 and api.info(ic)["scale_warnings"] == []
    # 되돌리면 옮겨 받은 축척과 주의가 돌아옵니다
    r = api.post("/api/images/%s/undo" % ic, {"base_version": api.version(ic)})
    assert r.status_code == 200, r.get_json()
    assert codes(api.info(ic)["scale_warnings"]) == ["exif_dpi_camera"]
    # 스캐너 EXIF 축척을 옮기면 예전대로(주의 없음, exif_camera 키 없음)
    folder2 = str(tmp_path / "스캐너 폴더")
    s1 = camera_jpeg(folder2, "가.jpg", make="EPSON", model="V850", dpi=600, capture=())
    s2 = camera_jpeg(folder2, "나.jpg", make="EPSON", model="V850", dpi=600, capture=(), index=2)
    j1, j2 = api.open(s1, s2)
    assert put_scale(api, j1, {"method": "dpi", "from": "exif"}).status_code == 200
    assert api.post("/api/images/%s/scale/apply-folder" % j1, {"base_version": api.version(j1)}).status_code == 200
    s = api.info(j2)["scale"]
    assert s["from"] == "folder" and "exif_camera" not in s and api.info(j2)["scale_warnings"] == []


# ---------------------------------------------------------------------------
# (나) 화면: 'EXIF 후보' 줄을 카메라 사진이면 접는 칸 안으로(정적 구조와 함수 동작)
# ---------------------------------------------------------------------------

def _page():
    from test_app_static_ui import INDEX_HTML, _Collector, read_text
    c = _Collector()
    c.feed(read_text(INDEX_HTML))
    c.close()
    assert c.problems == [] and c.stack == []
    return c


def test_나_접는_칸은_EXIF_후보_줄_바로_다음(tmp_path):
    from test_app_static_ui import by_id, has_class
    page = _page()
    ids = by_id(page)
    box, fold = ids["scale-exif-box"], ids["scale-exif-camera-box"]
    assert fold["tag"] == "details" and has_class(fold, "more") and "hidden" in fold["attrs"]
    assert any(p["attrs"].get("id") == "scale-section" for p in fold["parents"])
    assert ids["scale-exif-camera-line"]["tag"] == "summary" and ids["scale-exif-camera-line"]["parents"][-1] is fold
    assert ids["scale-exif-camera-note"]["parents"][-1] is fold and has_class(ids["scale-exif-camera-note"], "note")
    # 같은 부모 안에서 EXIF 후보 줄 바로 다음 요소가 접는 칸입니다(기능은 줄 하나·단추 하나)
    sibs = [e for e in page.elements if e["parents"] and e["parents"][-1] is box["parents"][-1]]
    assert sibs[sibs.index(box) + 1] is fold
    assert [e["attrs"].get("id") for e in page.elements if e["tag"] == "button"].count("scale-exif-button") == 1


def test_나_renderExifCandidate_동작(tmp_path):
    from test_app_sg_ui import _need_node, js_function, run_node
    from test_app_static_ui import APP_JS, read_text
    _need_node()
    js = read_text(APP_JS)
    stub = """
function node(id) { return {id: id, hidden: true, open: false, textContent: '', parentElement: null, kids: []}; }
const section = node('scale-section');
const nodes = {};
for (const id of ['scale-exif-box', 'scale-exif-camera-box', 'scale-exif-line', 'scale-exif-camera-line',
                  'scale-exif-camera-note']) { nodes[id] = node(id); }
function put(parent, child, at) {
  if (child.parentElement) { const k = child.parentElement.kids; k.splice(k.indexOf(child), 1); }
  child.parentElement = parent;
  if (at === undefined) { parent.kids.push(child); } else { parent.kids.splice(at, 0, child); }
}
for (const n of [nodes['scale-exif-box'], nodes['scale-exif-camera-box']]) {
  n.append = function (c) { put(this, c); };
  n.before = function (c) { put(this.parentElement, c, this.parentElement.kids.indexOf(this)); };
}
put(section, nodes['scale-exif-box']);
put(section, nodes['scale-exif-camera-box']);
put(nodes['scale-exif-box'], nodes['scale-exif-line']);
const $ = (id) => nodes[id];
let exifFoldImage = null;
"""
    run = """
const where = () => ({row: nodes['scale-exif-box'].parentElement.id,
  order: section.kids.map((k) => k.id), rowHidden: nodes['scale-exif-box'].hidden,
  foldHidden: nodes['scale-exif-camera-box'].hidden, open: nodes['scale-exif-camera-box'].open,
  lineHidden: nodes['scale-exif-line'].hidden, line: nodes['scale-exif-line'].textContent,
  summary: nodes['scale-exif-camera-line'].textContent, note: nodes['scale-exif-camera-note'].textContent});
out = [];
renderExifCandidate({id: 'a'}, true, '314 dpi', 'OLYMPUS CORPORATION TG-6'); out.push(where());
nodes['scale-exif-camera-box'].open = true;
renderExifCandidate({id: 'a'}, true, '314 dpi', 'OLYMPUS CORPORATION TG-6'); out.push(where());   // 같은 사진: 연 채
renderExifCandidate({id: 'a'}, false, '314 dpi', 'OLYMPUS CORPORATION TG-6'); out.push(where());  // EXIF 를 쓰는 중
renderExifCandidate({id: 'b'}, true, '600 dpi', ''); out.push(where());                            // 스캐너 사진
nodes['scale-exif-camera-box'].open = true;
renderExifCandidate({id: 'c'}, true, '314 dpi', 'X'); out.push(where());                           // 다른 사진: 닫음
renderExifCandidate({id: 'd'}, false, '', ''); out.push(where());                                   // EXIF 없음
"""
    got = run_node(tmp_path, stub + js_function(js, "renderExifCandidate") + run, None)
    cam = {"row": "scale-exif-camera-box", "order": ["scale-exif-camera-box"], "rowHidden": False, "lineHidden": True,
           "line": "EXIF 후보: 314 dpi", "summary": "EXIF 후보: 314 dpi · 카메라 값",
           "note": "카메라(OLYMPUS CORPORATION TG-6)가 적은 dpi는 실제 크기와 관계없습니다."}
    assert got[0] == dict(cam, foldHidden=False, open=False)
    assert got[1] == dict(cam, foldHidden=False, open=True)
    assert got[2] == dict(cam, foldHidden=True, open=True)
    assert got[3] == {"row": "scale-section", "order": ["scale-exif-box", "scale-exif-camera-box"], "rowHidden": False,
                      "foldHidden": True, "open": False, "lineHidden": False, "line": "EXIF 후보: 600 dpi",
                      "summary": "", "note": ""}
    assert got[4]["row"] == "scale-exif-camera-box" and got[4]["open"] is False and got[4]["foldHidden"] is False
    assert got[4]["note"] == "카메라(X)가 적은 dpi는 실제 크기와 관계없습니다."
    assert got[5]["row"] == "scale-section" and got[5]["rowHidden"] is True and got[5]["foldHidden"] is True
    assert got[5]["order"] == ["scale-exif-box", "scale-exif-camera-box"]


def test_나_renderScale_이_서버의_exif_camera_를_넘김():
    from test_app_sg_ui import js_function
    from test_app_static_ui import APP_JS, read_text
    body = js_function(read_text(APP_JS), "renderScale")
    assert "renderExifCandidate(info, hasExif && scale.from !== 'exif'" in body
    assert "file.exif_camera" in body
    assert "$('scale-exif-box').hidden" not in body          # 보이기·숨기기는 renderExifCandidate 한 곳에서
