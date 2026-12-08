# 글꼴

QA 그림에 한글(물체 번호, '주의' 줄, 범주 이름)을 쓰기 위한 글꼴입니다. 인터넷 없이 쓰도록 프로젝트 안에 둡니다(docs/DESIGN.md 3장, CLAUDE.md).

| 파일 | 굵기 | 쓰는 곳 |
|---|---|---|
| `Pretendard-Regular.otf` | 400 | 주의 줄의 이유 글 |
| `Pretendard-SemiBold.otf` | 600 | 물체 번호, '주의' 라벨 |
| `Pretendard-OFL.txt` | — | 사용 허락서(SIL Open Font License 1.1) |

- 출처: npm 패키지 `pretendard` 1.3.9의 `dist/public/static/`(tarball sha512 `PaQAADyLY5v4kYFwkpSJHbSSYIkiriY/1xXw75TKoZ9UQQqeU+tvP05yTdZAWibiIYoo8ZKtRv8PM7w0IaywSw==`를 받은 뒤 확인함). 원 저장소는 https://github.com/orioncactus/pretendard 입니다.
- 받은 날: 2026-12-08. 파일을 고치지 않았습니다.
- SHA-256
  - `Pretendard-Regular.otf` 3ffbacde6ab8411f1d2db54bb9b1f0b3ee2a738932033722cf0388c06aed1c93
  - `Pretendard-SemiBold.otf` c89bc43027dc7cde5726e96223376f8eec09302b2fc1f8147fd5b57cfc376118
  - `Pretendard-OFL.txt` b04538c9abec39a3db75108cf0af0fd9c77032fe8aa2cf38345b4d250e98e38e
- 화면(Phase 4)에는 같은 패키지의 woff2를 화면 정적 파일 폴더에 따로 넣습니다.
- SF Pro는 넣지 않습니다(Apple 글꼴 사용 조건이 Apple 플랫폼용 시안 제작으로 한정됨).
