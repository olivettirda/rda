# 글꼴

QA 그림과 화면에 한글을 쓰기 위한 글꼴입니다. 인터넷 없이 쓰도록 프로젝트 안에 둡니다(docs/DESIGN.md 3장, CLAUDE.md).

| 파일 | 굵기 | 쓰는 곳 |
|---|---|---|
| `Pretendard-Regular.otf` | 400 | QA 그림: 주의 줄의 이유 글. 화면: 본문·표·보조 설명 |
| `Pretendard-Medium.otf` | 500 | 화면: 버튼·입력·값, 작은 머리글 |
| `Pretendard-SemiBold.otf` | 600 | QA 그림: 물체 번호, '주의' 라벨. 화면: 구역 제목, 물체 번호 알약, 구획 버튼의 선택 칸 |
| `Pretendard-Bold.otf` | 700 | 화면: 화면 제목 |
| `Pretendard-OFL.txt` | — | 사용 허락서(SIL Open Font License 1.1) |

- 출처: npm 패키지 `pretendard` 1.3.9의 `dist/public/static/`(tarball sha512 `PaQAADyLY5v4kYFwkpSJHbSSYIkiriY/1xXw75TKoZ9UQQqeU+tvP05yTdZAWibiIYoo8ZKtRv8PM7w0IaywSw==`를 받은 뒤 확인함). 원 저장소는 https://github.com/orioncactus/pretendard 입니다.
- 받은 날: 400·600은 2026-12-08, 500·700은 2026-12-09입니다. 두 번 모두 같은 tarball(sha512 같음)에서 꺼냈습니다. 파일을 고치지 않았습니다.
- 굵기는 각 파일의 OS/2 표 `usWeightClass` 값(400·500·600·700)으로 확인했습니다.
- SHA-256
  - `Pretendard-Regular.otf` 3ffbacde6ab8411f1d2db54bb9b1f0b3ee2a738932033722cf0388c06aed1c93
  - `Pretendard-Medium.otf` d39e50e4bb52b4993b6a4eeb821a171254745bd824446af01e1f616b89fface0
  - `Pretendard-SemiBold.otf` c89bc43027dc7cde5726e96223376f8eec09302b2fc1f8147fd5b57cfc376118
  - `Pretendard-Bold.otf` 2e91915fab54df71cc9598ebf608b2bdb54c6fe3c066ac61dff0bc44fca71cc7
  - `Pretendard-OFL.txt` b04538c9abec39a3db75108cf0af0fd9c77032fe8aa2cf38345b4d250e98e38e
- 화면도 이 폴더의 OTF를 서버가 /fonts/ 로 내줍니다(한 곳에만 둠). 두 곳에 두면 판이 어긋날 수 있어 woff2를 따로 넣지 않습니다(docs/PHASE4_PLAN.md 10장).
- SF Pro는 넣지 않습니다(Apple 글꼴 사용 조건이 Apple 플랫폼용 시안 제작으로 한정됨).
