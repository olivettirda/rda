# 실제 ImageJ 1.54p 대조 자료: Analyze Particles 의 Include holes · Exclude on edges · 최소 크기

이 폴더의 자료는 `tests/crosscheck/test_imagej_include_holes.py` 가 씁니다.
그 시험은 `plantimg.pipeline.separate_objects` 의 구멍 처리(사용자 결정 V-D4-01, 2026-12-08)가
실제 ImageJ 의 Analyze Particles 와 같은 물체를 남기는지 봅니다.

**시험을 돌리는 데 java 와 ImageJ 는 필요 없습니다.** ImageJ 결과는 `imagej_include_holes.npz` 에 이미 들어 있습니다.
java 와 ImageJ 는 아래 '다시 만드는 법'으로 자료를 새로 만들 때만 씁니다.

## 파일

| 파일 | 내용 |
|---|---|
| `imagej_include_holes.npz` | 영상 70장과 ImageJ 실행 1120회의 결과, 테두리 조각을 지운 영상 70장과 ImageJ 실행 280회의 결과(아래 '배열의 뜻') |
| `gen_ij_holes.py` | 영상과 실행 목록(manifest.tsv)을 만들고, ImageJ 결과(out_ij.tsv)를 npz 하나로 묶는 스크립트 |
| `PaBatch.java` | ImageJ 1.54p 의 `ParticleAnalyzer` 를 실행 목록대로 돌려 out_ij.tsv 를 쓰는 java 도구 |

## 만든 방법

1. `gen_ij_holes.py masks` 가 무작위 이진 영상 70장을 만듭니다.
   - 크기는 모두 160 × 220 px(세로 × 가로)이고, 난수 씨앗은 20261208 로 고정했습니다.
   - 종류는 7가지이고 종류마다 10장입니다: `holes`(구멍과 구멍 속 먼지가 있는 타원), `edge`(영상 테두리에 걸친 타원),
     `ring`(고리, 고리 속 물체, 겹 고리), `touch`(맞닿은 타원), `cut`(1 px 선으로 자른 타원), `noise`(흐린 무작위 무늬),
     `speck`(타원 + 1 % 무작위 점).
   - 영상마다 16가지 조건을 manifest.tsv 에 적습니다:
     Include holes 켬/끔 × Exclude on edges 켬/끔 × 최소 크기 0 / 12.5 / 50 / 200 px(최대 크기는 무한대).
2. `PaBatch.java` 가 ImageJ 1.54p 로 각 줄을 돌립니다.
   - 이진 영상의 물체 값은 255, 배경 값은 0 입니다. `Prefs.blackBackground = true` 와 문턱 255~255 를 씁니다.
   - 옵션은 `SHOW_NONE | RECORD_STARTS` 이고, 조건에 따라 `INCLUDE_HOLES` 와 `EXCLUDE_EDGE_PARTICLES` 를 더합니다.
   - 측정 항목은 `AREA` 입니다. 축척은 없으므로(픽셀 단위) 최소 크기는 px 입니다.
   - 원형도는 기본값 0~1 입니다.
   - 남은 입자마다 `XStart, YStart, Area` 를 out_ij.tsv 에 씁니다. `XStart, YStart` 는 ImageJ 가 그 입자를 처음 만난
     픽셀, 곧 래스터 순서(맨 윗줄, 그 줄의 가장 왼쪽)의 첫 픽셀입니다. `Area` 는 픽셀 수입니다.
3. `gen_ij_holes.py pack` 이 영상과 결과를 `imagej_include_holes.npz` 하나로 묶습니다.

2026-12-08 덧붙임(검증 지적 VH-N2): 1. 에서 영상마다 '영상 테두리에 닿은 8-연결 조각을 지운 영상'(`sNNN_종류.pgm`)도
만들고, Include holes 켬 + Exclude on edges 켬 × 최소 크기 4가지(280회)를 manifest.tsv 끝에 더합니다. 난수를 더 쓰지
않으므로 원래 70장·1120회의 배열은 덧붙이기 전과 바이트까지 같습니다(덧붙이며 확인함). npz 에는 `strip_` 으로 시작하는
배열로 따로 넣습니다.

쓴 판: ImageJ 1.54p(`ij-1.54p.jar`, MANIFEST 의 Implementation-Version 1.54p,
SHA-256 `2e1a09961dfb41cee66ddc821b2577a41a072566ce45a49bae69267099741e20`),
OpenJDK 21.0.13.1, headless(`-Djava.awt.headless=true`). 자료는 2026-12-08 에 만들었습니다.

## 다시 만드는 법

이 폴더에서 바로 돌리면 이 폴더에 `masks/` 폴더와 npz 를 새로 씁니다. 그러니 세 파일을 다른 작업 폴더에 복사해서 돌리십시오.
`ij-1.54p.jar` 는 같은 작업 폴더에 둡니다(저장소에는 넣지 않았습니다).

```
python gen_ij_holes.py masks
javac -cp ij-1.54p.jar PaBatch.java
java -Djava.awt.headless=true -cp ij-1.54p.jar:. PaBatch masks
python gen_ij_holes.py pack
```

Windows 에서는 셋째 줄의 `ij-1.54p.jar:.` 를 `ij-1.54p.jar;.` 로 씁니다.
새로 만든 npz 를 이 폴더의 것과 바꾸면 시험이 새 자료로 돌아갑니다.

## 배열의 뜻(`imagej_include_holes.npz`)

| 이름 | 모양·자료형 | 뜻 |
|---|---|---|
| `masks_packed` | (70, 160, 28) uint8 | 영상 70장. `np.packbits(masks, axis=-1)` 로 가로를 비트로 묶은 것입니다. 풀 때는 `np.unpackbits(masks_packed, axis=-1)[..., :220].astype(bool)` |
| `shape` | (3,) int64 | 풀린 영상 묶음의 모양 [70, 160, 220] |
| `mask_names` | (70,) 문자열 | 영상 파일 이름(`m000_holes.pgm` 등). 이름순이며 `masks_packed` 의 순서와 같습니다 |
| `run_mask` | (1120,) int16 | 실행마다 쓴 영상의 번호(`mask_names` 의 자리) |
| `run_include_holes` | (1120,) int8 | 실행마다 Include holes 를 켰으면 1, 껐으면 0 |
| `run_exclude_edges` | (1120,) int8 | 실행마다 Exclude on edges 를 켰으면 1, 껐으면 0 |
| `run_min_px` | (1120,) float64 | 실행마다 최소 크기(px). 0, 12.5, 50, 200 가운데 하나 |
| `part_run` | (21440,) int32 | ImageJ 가 남긴 입자마다 그 입자가 나온 실행 번호. 오름차순입니다 |
| `part_xstart` | (21440,) int16 | 입자의 XStart(첫 픽셀의 x) |
| `part_ystart` | (21440,) int16 | 입자의 YStart(첫 픽셀의 y) |
| `part_area` | (21440,) int32 | 입자의 Area(픽셀 수). Include holes 를 켜면 바깥 윤곽 안 전체의 픽셀 수입니다 |
| `imagej_version` | () 문자열 | `1.54p` |
| `strip_masks_packed` | (70, 160, 28) uint8 | 테두리에 닿은 8-연결 조각을 지운 영상. k 번째는 `masks_packed` 의 k 번째에서 만든 것입니다. 푸는 법은 위와 같습니다 |
| `strip_run_mask` | (280,) int16 | 실행마다 쓴 영상의 번호(`mask_names` 의 자리. 지운 영상은 그 번호의 영상에서 만든 것) |
| `strip_run_min_px` | (280,) float64 | 실행마다 최소 크기(px). Include holes 와 Exclude on edges 는 모두 켬입니다 |
| `strip_part_run`, `strip_part_xstart`, `strip_part_ystart`, `strip_part_area` | (4862,) | 위 `part_*` 와 같은 뜻(지운 영상의 실행) |

한 실행의 입자는 ImageJ 결과표의 순서(래스터 순서) 그대로입니다.

## 시험이 견주는 것

각 실행마다 `separate_objects(mask, '종자', settings={'split': False, 'fill': Include holes,
'exclude_edges': Exclude on edges, 'min_area_px': 최소 크기}, mm_per_px=None)` 를 돌립니다.
결과의 물체마다 (첫 픽셀 x, 첫 픽셀 y, 넓이 px) 를 ImageJ 목록과 견줍니다.

- Include holes 끔: 모든 실행에서 목록이 똑같아야 합니다.
- Include holes 켬 + Exclude on edges 끔: 똑같아야 합니다.
- Include holes 켬 + Exclude on edges 켬(첫째 시험): ImageJ 목록은 우리 목록에 순서대로 모두 있어야 합니다.
  우리에게만 있는 물체는 모두 '테두리에 닿아 빠진 물체의 자기 구멍 안에 있던 물체'여야 합니다.
  이것이 plantimg 가 ImageJ 와 일부러 다르게 한 한 곳입니다(plantimg/pipeline.py 첫머리).
  ImageJ 는 테두리로 빠진 물체 안의 물체도 함께 지우지만, plantimg 는 풀어서 따로 판정합니다.

- Include holes 켬 + Exclude on edges 켬(둘째 시험, 검증 지적 VH-N2): 원래 영상을 켬·켬으로 돌린 우리 목록은
  '테두리 조각을 지운 영상'을 ImageJ 로 돌린 목록과 (첫 픽셀 x, 첫 픽셀 y, 넓이) 까지 똑같아야 합니다.
  곧 풀어 준 물체는 'ImageJ 에서 테두리 물체가 없었다면 남았을 물체'와 넓이까지 같습니다.

2026-12-08 결과(Python 3.13, 실행을 고르지 않고 모두 돌림, 두 시험 합쳐 4초 남짓):
- 목록이 똑같은 실행: Include holes 끔 560회(가장자리 끔 280, 켬 280), 켬·가장자리 끔 280회, 켬·가장자리 켬 256회.
- 켬·가장자리 켬 24회에서 우리에게만 풀어 준 물체가 있었습니다(물체 43개). 모두 테두리 물체의 자기 구멍 안이었습니다.
- 테두리 조각을 지운 영상의 ImageJ 결과와 켬·켬 목록이 똑같음: 280/280회(풀어 준 물체가 있는 실행 24회).

## 확인하지 못한 것

- 형태 계측의 기준값(`tests/fixtures/imagej_reference.csv`)은 ImageJ 1.54u 로 만들었습니다. 이 자료는 1.54p 로 만들었습니다.
  1.54p 와 1.54u 의 Analyze Particles(Include holes, Exclude on edges, 크기 거르기)가 같은지는 확인하지 못했습니다.
- 분리(Watershed)를 켠 경우는 이 자료에 없습니다. 모든 실행이 분리 없이 Analyze Particles 만 돌린 것입니다.
- 축척을 준 경우(mm² 로 넣은 최소 크기)는 이 자료에 없습니다. 최소 크기는 모두 px 입니다.
- 영상은 모두 합성입니다. 실제 사진은 넣지 않았습니다.
