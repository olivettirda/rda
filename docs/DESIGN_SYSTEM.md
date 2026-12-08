# Claude Code용 종합 UI/UX 디자인 가이드

> 이 문서는 docs/DESIGN.md(디자인 기준 — 애플식 흑백 + 틸블루 하나)를 따른다. 둘이 다르면 docs/DESIGN.md 가 우선한다.

흑백을 기본으로 하고 강조색은 틸블루 `#017F97` 하나만 쓰는 디자인 시스템입니다. docs/DESIGN.md의 기준 위에 웹앱 실무 패턴(입력, 버튼, 탐색, 피드백, 접근성, 반응형)을 정리했습니다. 이 문서의 CSS 예제는 색을 `var(--…)` 토큰으로만 씁니다. 옛 기준(DMRT 녹색 바탕, 상태 색 등)에서 바뀐 것은 부록에 모았습니다.

---

## 1. 디자인 시스템 기초

### 1.1 색상 체계

색과 그림자 값은 아래 토큰 블록에만 둡니다. 원문은 docs/DESIGN.md 2.1이고, 이 블록은 원문과 글자 하나 다르지 않게 둡니다. 다른 CSS에서는 색 값을 직접 쓰지 않고 `var(--…)`만 씁니다.

```css
:root {
  /* 바탕 */
  --bg:             #FFFFFF;
  --bg-secondary:   #F2F2F7;  /* 사이드바, 표 줄무늬, 보조 버튼 */
  --bg-tertiary:    #E5E5EA;  /* 구획 버튼 바탕 */
  --bg-raised:      #FFFFFF;  /* 구획 버튼의 선택 칸 */
  --separator:      #D1D1D6;  /* 구분선, 입력 테두리 */
  --hairline:       #E5E5EA;  /* 목록 행 사이 */
  --band:           #1C1C1E;  /* 제목 띠(쓸 때만, 5장) */
  --on-band:        #FFFFFF;

  /* 글자 */
  --text:           #1C1C1E;
  --text-secondary: #6C6C70;
  --text-tertiary:  #8E8E93;  /* 자리표시, 비활성 */

  /* 강조: 틸블루 하나 */
  --accent:         #017F97;  /* 글자, 아이콘, 선, 초점 링 */
  --accent-fill:    #017F97;  /* 채운 버튼, 켜진 토글, 진행 막대 */
  --accent-pressed: #01697D;  /* 채운 버튼의 호버·눌림(같은 색상, 조금 어둡게) */
  --accent-tint:    #E1F0F3;  /* 틸블루 12 %: 선택한 행, 파일을 끌어 올린 영역 */
  --on-accent:      #FFFFFF;

  /* 오류 */
  --danger:         #DC3545;

  --shadow-float:   0 8px 30px rgba(0, 0, 0, 0.12);
}

@media (prefers-color-scheme: dark) {
  :root {
    --bg:             #1C1C1E;
    --bg-secondary:   #2C2C2E;
    --bg-tertiary:    #3A3A3C;
    --bg-raised:      #636366;
    --separator:      #48484A;
    --hairline:       #3A3A3C;
    --band:           #2C2C2E;
    --on-band:        #FFFFFF;
    --text:           #FFFFFF;
    --text-secondary: #AEAEB2;
    --text-tertiary:  #8E8E93;
    --accent:         #00A1B8;  /* #017F97은 어두운 바탕에서 글자로 쓰기에 대비가 모자람 */
    --accent-fill:    #017F97;  /* 채운 버튼은 밝은 화면과 같은 색 + 흰 글자 */
    --accent-pressed: #01697D;
    --accent-tint:    #16373D;  /* #00A1B8 20 % */
    --on-accent:      #FFFFFF;
    --danger:         #FF6165;
  }
}
```

- 틸블루 `#017F97`은 DMRT 컬러칩의 primary-main입니다. 같은 컬러칩의 밝은 단계는 어두운 화면의 글자(`--accent`)와 그림·차트(docs/DESIGN.md 9장)에만 씁니다.
- 회색 값은 Apple HIG의 시스템 회색입니다.
- 웹앱은 HTML 파일 하나로 되어 있습니다. 그래서 각 HTML `<style>` 맨 위에 이 블록을 그대로 넣고, 그 블록을 그 파일의 토큰 파일로 봅니다.
- 1.2~1.4와 2.2의 `:root` 블록(글꼴·간격·모양·브레이크포인트)도 이 토큰 블록 바로 아래에 함께 넣습니다. 이 블록들에는 색 값이 없습니다.
- 그림·차트의 계열 색은 docs/DESIGN.md 9장을 따릅니다.

#### 쓰는 자리 (docs/DESIGN.md 2.2)

| 색 | 쓰는 곳 | 쓰지 않는 곳 |
|---|---|---|
| 틸블루 채움 `--accent-fill` | 주 버튼 하나, 켜진 토글, 진행 막대 | 넓은 면, 제목 띠, 카드·아이콘 바탕 |
| 틸블루 글자·선 `--accent` | 링크, 글자 버튼, 선택 표시(✓·테두리), 활성 탭 표시, 초점 링, 태그 테두리, 문서의 구역 번호·작은 머리글 | 본문, 제목, 값 강조, 경고 |
| 틸블루 옅은 바탕 `--accent-tint` | 선택한 표 행, 파일을 끌어 올린 끌어다 놓기 영역 | 평소 바탕, 카드 |
| 빨강 `--danger` | 오류·실패 문구, 삭제처럼 되돌릴 수 없는 동작의 글자 | 강조, 주의 |
| 회색 단계 | 보조 글자, 구분선, 회색 면, 비활성 | — |

- 틸블루로 채운 버튼은 한 화면에 하나, 지금 할 일(주 동작)에만 둡니다. 켜진 토글과 진행 막대는 이 수에 넣지 않습니다.
- 성공·주의·정보용 색은 따로 두지 않습니다. 성공은 ✓와 글자로, 주의는 '주의' 글자 라벨과 이유 한 줄로, 정보는 색 없는 글자로 나타냅니다.
- 진한 색 면이나 색 띠를 깔지 않습니다. 머리 영역도 흰 바탕입니다(5.1).
- 그라데이션, 무늬, 글자 그림자를 쓰지 않습니다. 채움은 단색입니다.
- 색만으로 뜻을 전하지 않습니다. 기호(✓ ● X), 글자, 선 모양을 함께 씁니다.

### 1.2 타이포그래피

- 화면 글꼴은 Pretendard(SIL OFL 1.1)입니다. 글꼴 파일을 프로젝트 안에 넣어 인터넷 없이 씁니다.
- 웹 글꼴 링크(CDN)로 글꼴을 불러오지 않습니다.
- SF Pro는 넣지 않습니다. Apple 글꼴의 사용 조건이 Apple 플랫폼용 시안 제작으로 한정돼 있습니다.
- 화면 안의 차트도 화면 글꼴을 씁니다. 보고서·논문에 넣을 그림·차트를 파일로 내보낼 때만 KoPub돋움(Light·Medium·Bold)을 씁니다.
- 기울임꼴을 쓰지 않습니다. 학명·유전자 기호만 예외입니다.
- 한글 줄바꿈은 `word-break: keep-all`입니다. 표 머리글은 한 줄로 둡니다.
- 11 px보다 작은 글자는 쓰지 않습니다.
- 화면에서는 굵기 300 이하를 쓰지 않습니다.

| 용도 | 크기/줄 높이(px) | 굵기 |
|---|---|---|
| 화면 제목 | 22/30 | 700 |
| 구역 제목 | 16/24 | 600 |
| 본문·표 | 14/22 | 400 |
| 버튼·입력 | 14/20 | 500 |
| 보조 설명 | 13/20 | 400 |
| 작은 머리글 | 12/16, 자간 0.06em | 500 |
| 단위·각주 | 11/16 | 400 |

```css
/* 글꼴 파일: 프로젝트 안에 두고 불러옴. 쓰는 굵기(400·500·600·700)마다 하나씩, 경로는 앱 위치에 맞춤 */
@font-face {
    font-family: "Pretendard";
    font-weight: 400;
    src: url("fonts/Pretendard-Regular.otf") format("opentype");
}

:root {
    /* 글꼴 */
    --font-primary: "Pretendard", "Apple SD Gothic Neo", "Malgun Gothic", "Noto Sans KR", sans-serif;
    --font-code: 'D2Coding', 'Consolas', monospace;  /* 고정폭: 새 기준에 규칙 없음, 인터넷 없이 되는 스택 */

    /* 크기 / 줄 높이 */
    --font-size-title: 22px;     --line-height-title: 30px;     /* 화면 제목 700 */
    --font-size-section: 16px;   --line-height-section: 24px;   /* 구역 제목 600 */
    --font-size-body: 14px;      --line-height-body: 22px;      /* 본문·표 400 */
    --font-size-control: 14px;   --line-height-control: 20px;   /* 버튼·입력 500 */
    --font-size-caption: 13px;   --line-height-caption: 20px;   /* 보조 설명 400 */
    --font-size-label: 12px;     --line-height-label: 16px;     /* 작은 머리글 500 */
    --font-size-note: 11px;      --line-height-note: 16px;      /* 단위·각주 400 */

    /* 굵기 */
    --font-regular: 400;   /* 본문 */
    --font-medium: 500;    /* 버튼·값 */
    --font-semibold: 600;  /* 구역 제목, 선택 항목 */
    --font-bold: 700;      /* 화면 제목 */

    /* 자간 */
    --tracking-title: -0.01em;  /* 제목 */
    --tracking-label: 0.06em;   /* 작은 머리글 */
}

/* 바탕 글자 */
body {
    font-family: var(--font-primary);
    font-size: var(--font-size-body);
    line-height: var(--line-height-body);
    color: var(--text);
    background: var(--bg);
    word-break: keep-all;
}

/* 숫자: 자릿수 맞춤 */
.numeric {
    font-variant-numeric: tabular-nums;
}
```

- 'Noto Sans KR'은 대체 순서의 넷째 이름일 뿐이고 불러오지 않습니다.

### 1.3 간격 시스템 (4의 배수)
```css
:root {
    --space-1: 0.25rem;   /* 4px */
    --space-2: 0.5rem;    /* 8px */
    --space-3: 0.75rem;   /* 12px */
    --space-4: 1rem;      /* 16px */
    --space-6: 1.5rem;    /* 24px */
    --space-8: 2rem;      /* 32px */
    --space-12: 3rem;     /* 48px */
}
```

- 간격은 4, 8, 12, 16, 24, 32, 48 px만 씁니다.

### 1.4 모양·크기·움직임
```css
:root {
    /* 모서리 */
    --radius-control: 8px;   /* 버튼·입력 */
    --radius-card: 12px;     /* 카드·묶음(표 감싸개, 파일 영역 포함) */
    --radius-dialog: 14px;   /* 대화상자 */
    --radius-pill: 999px;    /* 태그 */

    /* 높이 */
    --control-height: 32px;     /* 주 버튼, 입력·선택 상자 */
    --control-height-lg: 40px;  /* 단일 열 도구의 주 버튼 */
    --touch-target: 44px;       /* 터치 화면에서 누르는 영역(보이는 크기는 그대로, 9.1) */

    /* 움직임 */
    --duration-fast: 150ms;
    --duration-base: 200ms;
}
```

- 선은 1 px 한 겹입니다. 두꺼운 테두리, 이중선을 쓰지 않습니다.
- 그림자는 떠 있는 것(대화상자, 메뉴·드롭다운, 알림)에만 `--shadow-float`를 씁니다. 카드·머리 영역·버튼에는 그림자를 쓰지 않습니다.
- 카드는 그림자 대신 1 px `--separator` 테두리나 `--bg-secondary` 면으로 나눕니다.
- 호버는 색만 바꿉니다. 크기·위치를 움직이지 않습니다.
- 움직임은 150~200 ms입니다. `prefers-reduced-motion`이면 끕니다(9.1).

---

## 2. 레이아웃 구조

### 2.1 페이지 구조
```
┌─────────────────────────────────────────────────┐
│  Header (고정, 흰 바탕 + 아래 1 px 선)            │
│  - 로고(좌측) / 메인메뉴(중앙) / 유틸리티(우측)     │
├─────────────────────────────────────────────────┤
│  Breadcrumb (선택적, 높이 40px)                   │
├─────────────────────────────────────────────────┤
│                                                 │
│  Main Content                                   │
│  - 최대 너비: 1200px (단일 열 도구는 860px)       │
│  - 좌우 패딩: 16px (모바일) / 24px (태블릿) /     │
│              32px (데스크톱)                     │
│                                                 │
├─────────────────────────────────────────────────┤
│  Footer (높이 자동)                              │
│  - 저작권, 링크, 연락처                           │
└─────────────────────────────────────────────────┘
```

docs/DESIGN.md 5장이 정한 배치 두 가지는 그 기준을 따릅니다.
- 단일 열 도구(한 장짜리 웹 도구): 최대 폭 860 px. 화면 제목, 한 줄 설명(회색), 1 px 선, 입력 묶음, 주 버튼 하나 순서입니다.
- 3단 화면(분석 프로그램): 도구 막대 아래에 사이드바 240 px, 가운데 작업 영역, 인스펙터 320 px를 둡니다. 창이 1100 px보다 좁으면 인스펙터를 접습니다.
- 빈 상태(파일을 넣기 전)에는 할 일을 한 문장으로 가운데에 씁니다(6.5).

### 2.2 그리드 시스템
```css
/* 12컬럼 그리드 */
.container {
    max-width: 1200px;
    margin: 0 auto;
    padding: 0 var(--space-4);
}

/* 단일 열 도구 */
.container-narrow {
    max-width: 860px;
}

/* 반응형 브레이크포인트: 참고값. @media 조건 안에는 var()를 쓸 수 없어 10.1에서는 px 값을 그대로 씀 */
:root {
    --breakpoint-sm: 576px;   /* 모바일 가로 */
    --breakpoint-md: 768px;   /* 태블릿 */
    --breakpoint-lg: 992px;   /* 데스크톱 */
    --breakpoint-xl: 1200px;  /* 대형 데스크톱 */
}
```

### 2.3 카드 컴포넌트
```css
/* 카드: 그림자 없이 1px 테두리로 나눔 */
.card {
    background: var(--bg);
    border: 1px solid var(--separator);
    border-radius: var(--radius-card);
    padding: var(--space-6);
}

/* 면으로 나누는 카드: 테두리 대신 회색 면 */
.card-filled {
    background: var(--bg-secondary);
    border: none;
}
```

- 회색 면 카드 안에서는 틸블루 작은 글자와 빨강 글자를 쓰지 않습니다(회색 면 위 4.2:1, 4.1:1, 9.3).

---

## 3. 입력 필드 (Form Elements)

### 3.1 텍스트 입력 필드 상태별 디자인

#### 기본 구조
```html
<div class="form-group">
    <label for="fieldId" class="form-label">
        레이블 텍스트
        <span class="required">*</span>
    </label>
    <div class="input-wrapper">
        <input type="text"
               id="fieldId"
               class="form-input"
               placeholder="예: 홍길동">
        <span class="input-icon"></span>
    </div>
    <p class="form-hint">안내 메시지 (선택적)</p>
    <p class="form-error">오류 메시지</p>
</div>
```

#### 상태별 스타일
```css
/* 기본 상태 */
.form-input {
    width: 100%;
    height: var(--control-height);  /* 보이는 높이 32px. 터치 화면의 누르는 영역은 9.1 */
    padding: 0 var(--space-3);
    font-family: inherit;
    font-size: var(--font-size-control);
    line-height: var(--line-height-control);
    color: var(--text);
    background: var(--bg);
    border: 1px solid var(--separator);
    border-radius: var(--radius-control);
    transition: border-color var(--duration-base) ease;
}

/* 플레이스홀더: 기울이지 않음 */
.form-input::placeholder {
    color: var(--text-tertiary);
}

/* 포커스 상태: 2px 틸블루 링, 2px 띄움. 번지는 그림자 없음 */
.form-input:focus {
    outline: 2px solid var(--accent);
    outline-offset: 2px;
}

/* 성공 상태: 테두리 색은 그대로, 오른쪽에 ✓ 기호(--text) */
.form-input.is-valid {
    padding-right: var(--space-8);  /* ✓ 기호 공간 */
}

/* 오류 상태: 테두리·바탕 색은 그대로, 입력 아래 오류 문구(.form-error)로 알림 */
.form-input.is-invalid {
    border-color: var(--separator);  /* 판단: 빨강 테두리는 docs/DESIGN.md 2.2 '쓰는 곳'에 없음 */
}

/* 비활성 상태: 글자만 흐리게, 바탕은 그대로 */
.form-input:disabled {
    color: var(--text-tertiary);
    cursor: not-allowed;
}

/* 읽기 전용 */
.form-input:read-only {
    background: var(--bg-secondary);
    border-style: dashed;
}
```

### 3.2 레이블과 플레이스홀더 원칙

| 요소 | 용도 | 규칙 |
|------|------|------|
| **레이블** | 필드 식별 | 항상 표시, 숨기지 않음 |
| **플레이스홀더** | 입력 예시/힌트 | 레이블 대체 금지, 보조용으로만 |
| **힌트 텍스트** | 상세 안내 | 필드 아래 배치, 항상 표시 |
| **오류 메시지** | 유효성 피드백 | 실시간 또는 제출 시 표시 |

```css
/* 레이블 */
.form-label {
    display: block;
    margin-bottom: var(--space-2);
    font-size: var(--font-size-control);
    line-height: var(--line-height-control);
    font-weight: var(--font-medium);
    color: var(--text);
}

/* 필수 표시: 빨강을 쓰지 않음(빨강은 오류 문구에만) */
.required {
    color: var(--text-secondary);
    margin-left: var(--space-1);
}

/* 힌트 텍스트 */
.form-hint {
    margin-top: var(--space-1);
    font-size: var(--font-size-caption);
    line-height: var(--line-height-caption);
    color: var(--text-secondary);
}

/* 오류 메시지: 무엇이 안 됐는지 + 어떻게 하면 되는지. 흰 바탕 위에만 */
.form-error {
    margin-top: var(--space-1);
    font-size: var(--font-size-caption);
    line-height: var(--line-height-caption);
    color: var(--danger);
    display: none;
}

.form-input.is-invalid + .form-error {
    display: block;
}
```

- 오류 문구 예: "날짜 형식이 맞지 않습니다. 2026-12-08처럼 입력해 주세요."

### 3.3 특수 입력 필드

#### 검색 필드
```css
.search-input {
    padding-left: var(--space-8);   /* 돋보기 아이콘 공간 */
    padding-right: var(--space-8);  /* 지우기 버튼 공간 */
}

.search-wrapper {
    position: relative;
}

/* 돋보기·지우기: 선 아이콘, 보조 글자색 */
.search-icon {
    position: absolute;
    left: 12px;
    top: 50%;
    transform: translateY(-50%);
    color: var(--text-secondary);
}

.search-clear {
    position: absolute;
    right: 12px;
    top: 50%;
    transform: translateY(-50%);
    color: var(--text-secondary);
    cursor: pointer;
    opacity: 0;
    transition: opacity var(--duration-base);
}

.search-input:not(:placeholder-shown) + .search-clear {
    opacity: 1;
}
```

#### 비밀번호 필드
```html
<div class="password-wrapper">
    <input type="password" class="form-input" id="password">
    <button type="button" class="toggle-password" aria-label="비밀번호 표시">
        <svg class="icon-eye">...</svg>
        <svg class="icon-eye-off" style="display:none">...</svg>
    </button>
</div>
```

#### 파일 업로드 (끌어다 놓기 영역)
```css
.file-upload {
    border: 2px dashed var(--separator);
    border-radius: var(--radius-card);
    padding: var(--space-8);
    text-align: center;
    color: var(--text);
    background: var(--bg);
    cursor: pointer;
    transition: border-color var(--duration-base) ease, background-color var(--duration-base) ease;
}

/* 안내 글자: 보조 설명 */
.file-upload-hint {
    font-size: var(--font-size-caption);
    line-height: var(--line-height-caption);
    color: var(--text-secondary);
}

/* 파일을 끌어 올렸을 때만 바꿈(호버에는 바꾸지 않음). 단색, 글자는 --text */
.file-upload.drag-over {
    border-color: var(--accent);
    background: var(--accent-tint);
}

/* 끌어 올린 동안 안내 글자도 --text (보조 글자 / 옅은 틸블루 4.47:1, 9.3) */
.file-upload.drag-over .file-upload-hint {
    color: var(--text);
}
```

- 영역 안에는 이모지나 큰 그림 대신 할 일 한 문장을 씁니다. 아이콘을 두면 선 아이콘(`--text-secondary`)을 씁니다.

### 3.4 셀렉트 박스 및 드롭다운
```css
.form-select {
    appearance: none;
    background-image: url("data:image/svg+xml,..."); /* 화살표 선 아이콘 */
    background-repeat: no-repeat;
    background-position: right 12px center;
    padding-right: var(--space-8);
}

/* 커스텀 드롭다운: 떠 있는 것이므로 그림자 */
.dropdown-menu {
    position: absolute;
    top: 100%;
    left: 0;
    right: 0;
    max-height: 300px;
    overflow-y: auto;
    background: var(--bg);
    border: 1px solid var(--separator);
    border-radius: var(--radius-card);  /* 판단: 새 기준에 메뉴 모서리 값 없음 */
    box-shadow: var(--shadow-float);
    z-index: 1000;
}

.dropdown-item {
    position: relative;
    padding: var(--space-3) var(--space-4) var(--space-3) var(--space-8);  /* 왼쪽은 ✓ 자리 */
    color: var(--text);
    cursor: pointer;
    transition: background-color var(--duration-fast);
}

.dropdown-item:hover {
    background: var(--bg-secondary);  /* 판단 */
}

/* 선택 항목: 채우지 않고 ✓(--accent)로 표시, 글자는 --text */
.dropdown-item.selected::before {
    content: "✓";
    position: absolute;
    left: var(--space-3);
    color: var(--accent);
}
```

---

## 4. 버튼 시스템

### 4.1 버튼 계층 구조
```
주 버튼 (지금 할 일, 한 화면에 하나) > 보조 버튼 (회색 면) > 글자 버튼 (틸블루 글자)
되돌릴 수 없는 동작: 빨강 글자 버튼 (확인 대화상자 안에서만 빨강 채움)
```

- 버튼 문구는 동사로 씁니다(분석, 내보내기, 되돌리기).

### 4.2 버튼 스타일
```css
/* 기본 버튼 */
.btn {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    gap: var(--space-2);
    height: var(--control-height);  /* 보이는 높이 32px. 터치 화면의 누르는 영역은 9.1 */
    padding: 0 var(--space-4);
    font-family: inherit;
    font-size: var(--font-size-control);
    line-height: var(--line-height-control);
    font-weight: var(--font-medium);
    border-radius: var(--radius-control);
    border: none;
    cursor: pointer;
    transition: background-color var(--duration-base) ease, color var(--duration-base) ease;
    text-decoration: none;
}

/* 주 버튼: 틸블루 채움, 한 화면에 하나 */
.btn-primary {
    background: var(--accent-fill);
    color: var(--on-accent);
}

/* 호버·눌림: 색만 조금 어둡게. 움직임·그림자 없음 */
.btn-primary:hover,
.btn-primary:active {
    background: var(--accent-pressed);
}

/* 보조 버튼: 회색 면 + 검정 글자, 테두리 없음 */
.btn-secondary,
.btn-outline {
    background: var(--bg-secondary);
    color: var(--text);
}

.btn-secondary:hover,
.btn-outline:hover {
    background: var(--bg-tertiary);  /* 판단 */
}

/* 글자 버튼: 틸블루 글자, 바탕 없음. 흰 바탕 위에만 */
.btn-text,
.btn-ghost {
    background: transparent;
    color: var(--accent);
}

/* 되돌릴 수 없는 동작: 빨강 글자 버튼. 흰 바탕 위에만 */
.btn-danger {
    background: transparent;
    color: var(--danger);
}

/* 확인 대화상자 안에서만 빨강으로 채움.
   글자는 --bg: 밝은 화면 흰 글자 4.53:1, 어두운 화면 검정 계열 글자 5.79:1 (9.3) */
.dialog .btn-danger {
    background: var(--danger);
    color: var(--bg);
}

/* 버튼 크기: 기본 32px, 단일 열 도구의 주 버튼 40px */
.btn-lg {
    height: var(--control-height-lg);
}

/* 전체 너비 */
.btn-block {
    width: 100%;
}

/* 비활성 상태: 글자만 --text-tertiary, 바탕은 그대로 */
.btn:disabled {
    color: var(--text-tertiary);
    cursor: not-allowed;
}

/* 로딩 상태 */
.btn.is-loading {
    pointer-events: none;
    position: relative;
    color: transparent;
}

.btn.is-loading::after {
    content: "";
    position: absolute;
    width: 20px;
    height: 20px;
    border: 2px solid currentColor;
    border-right-color: transparent;
    border-radius: 50%;
    animation: spin 0.6s linear infinite;
}

@keyframes spin {
    to { transform: rotate(360deg); }
}
```

- `.btn-outline`은 보조 버튼, `.btn-ghost`는 글자 버튼과 같습니다. 옛 이름으로 만든 앱을 위해 남겼습니다.
- 확인 필요: 비활성 규칙을 주 버튼에 그대로 쓰면 회색 글자 / 틸블루 채움 대비가 1.44:1입니다(9.3). 주 버튼의 비활성 모양은 사용자 확인 뒤 정합니다.

### 4.3 버튼 그룹
```css
.btn-group {
    display: flex;
    gap: var(--space-2);
}

.btn-group-connected .btn {
    border-radius: 0;
}

.btn-group-connected .btn:first-child {
    border-radius: var(--radius-control) 0 0 var(--radius-control);
}

.btn-group-connected .btn:last-child {
    border-radius: 0 var(--radius-control) var(--radius-control) 0;
}
```

- 여러 칸 가운데 하나를 고르는 버튼 묶음은 구획 버튼(5.3)을 씁니다.

---

## 5. 네비게이션 및 메뉴

### 5.1 헤더 네비게이션
```css
/* 머리 영역: 흰 바탕 + 큰 제목 + 아래 1px 선. 진한 색 띠·그림자 없음 */
.header {
    position: sticky;
    top: 0;
    height: 64px;
    background: var(--bg);
    color: var(--text);
    border-bottom: 1px solid var(--separator);
    display: flex;
    align-items: center;
    padding: 0 var(--space-6);
    z-index: 1000;
}

.header-title {
    font-size: var(--font-size-title);
    line-height: var(--line-height-title);
    font-weight: var(--font-bold);
    letter-spacing: var(--tracking-title);
}

/* 띠가 꼭 필요할 때만: --band 바탕 + --on-band 글자, 아래 모서리만 24px, 폭은 본문 폭.
   띠를 틸블루나 녹색으로 채우지 않음 */
.header-band {
    background: var(--band);
    color: var(--on-band);
    border-bottom: none;
    border-radius: 0 0 24px 24px;
    max-width: 1200px;  /* 본문(.container) 폭과 같게 */
    margin: 0 auto;
}

.header-band .nav-link,
.header-band .nav-link:hover,
.header-band .nav-link.active {
    color: var(--on-band);
}

.nav-menu {
    display: flex;
    gap: var(--space-1);
    list-style: none;
    margin: 0;
    padding: 0;
}

.nav-item {
    position: relative;
}

.nav-link {
    display: flex;
    align-items: center;
    gap: var(--space-2);
    padding: var(--space-3) var(--space-4);
    color: var(--text-secondary);
    text-decoration: none;
    border-radius: var(--radius-control);
    transition: color var(--duration-base);
}

.nav-link:hover,
.nav-link.active {
    color: var(--text);
}

/* 선택한 메뉴: 글자 600 */
.nav-link.active {
    font-weight: var(--font-semibold);
}

/* 드롭다운 표시 아이콘: 11px 이상(또는 선 아이콘) */
.nav-link.has-dropdown::after {
    content: "▼";
    font-size: var(--font-size-note);
    margin-left: var(--space-1);
    transition: transform var(--duration-base);
}

/* 호버로 움직이지 않음. 메뉴가 열린 상태에서만 뒤집음 */
.nav-link.has-dropdown[aria-expanded="true"]::after {
    transform: rotate(180deg);
}
```

### 5.2 사이드바 네비게이션
```css
.sidebar {
    width: 240px;
    height: 100vh;
    position: fixed;
    left: 0;
    top: 64px;  /* 헤더 높이 */
    background: var(--bg-secondary);
    border-right: 1px solid var(--separator);
    overflow-y: auto;
    padding: var(--space-4) 0;
}

.sidebar-section {
    margin-bottom: var(--space-6);
}

/* 사이드바 제목: 작은 머리글 */
.sidebar-title {
    padding: var(--space-2) var(--space-4);
    font-size: var(--font-size-label);
    line-height: var(--line-height-label);
    font-weight: var(--font-medium);
    color: var(--text-secondary);
    text-transform: uppercase;
    letter-spacing: var(--tracking-label);
}

.sidebar-link {
    display: flex;
    align-items: center;
    gap: var(--space-3);
    padding: var(--space-3) var(--space-4);
    color: var(--text);
    text-decoration: none;
    transition: background-color var(--duration-fast);
}

.sidebar-link:hover {
    background: var(--bg-tertiary);  /* 판단 */
}

/* 선택 항목: 글자 600 + 회색 단계 면(판단). 틸블루 글자·옆 선 없음 */
.sidebar-link.active {
    background: var(--bg-tertiary);
    color: var(--text);
    font-weight: var(--font-semibold);
}
```

- 회색 면 위에는 틸블루 작은 글자를 쓰지 않습니다(4.2:1, 9.3).

### 5.3 탭 네비게이션 (구획 버튼)
```css
/* 구획 버튼·탭: 회색 바탕 안에서 선택 칸만 흰색 + 글자 600. 글자는 모두 --text */
.tabs {
    display: inline-flex;
    gap: var(--space-1);
    padding: var(--space-1);
    background: var(--bg-tertiary);
    border-radius: var(--radius-card);
}

.tab {
    height: var(--control-height);
    padding: 0 var(--space-4);
    color: var(--text);
    background: none;
    border: none;
    border-radius: var(--radius-control);
    cursor: pointer;
    transition: background-color var(--duration-base);
    font-family: inherit;
    font-size: var(--font-size-control);
    font-weight: var(--font-medium);
}

/* 선택 칸: 틸블루로 채우지 않음 */
.tab.active {
    background: var(--bg-raised);
    font-weight: var(--font-semibold);
}

/* 탭이 많을 때(밑줄형, 판단): 선택 표시 선만 --accent, 글자는 --text */
.tabs-underline {
    display: flex;
    gap: var(--space-1);
    padding: 0;
    background: none;
    border-bottom: 1px solid var(--separator);
    border-radius: 0;
}

.tabs-underline .tab {
    border-radius: 0;
    border-bottom: 2px solid transparent;
}

.tabs-underline .tab.active {
    background: none;
    border-bottom-color: var(--accent);
}

.tab-content {
    padding: var(--space-6) 0;
}

.tab-panel {
    display: none;
}

.tab-panel.active {
    display: block;
    animation: fadeIn var(--duration-base) ease;
}
```

- 구획 버튼 바탕(`--bg-tertiary`) 위 글자는 `--text`를 씁니다(`--text-secondary`는 4.2:1).

### 5.4 브레드크럼
```css
.breadcrumb {
    display: flex;
    align-items: center;
    gap: var(--space-2);
    padding: var(--space-3) 0;
    font-size: var(--font-size-body);
}

.breadcrumb-item {
    color: var(--text-secondary);
}

.breadcrumb-item a {
    color: var(--accent);
    text-decoration: none;
}

.breadcrumb-item a:hover {
    text-decoration: underline;
}

.breadcrumb-separator {
    color: var(--text-tertiary);
}

.breadcrumb-item.current {
    color: var(--text);
    font-weight: var(--font-medium);
}
```

### 5.5 모바일 네비게이션 (햄버거 메뉴)
```css
.mobile-menu-toggle {
    display: none;
    width: var(--touch-target);
    height: var(--touch-target);
    background: none;
    border: none;
    cursor: pointer;
}

@media (max-width: 768px) {
    .mobile-menu-toggle {
        display: flex;
        flex-direction: column;
        justify-content: center;
        gap: var(--space-1);
    }

    .mobile-menu-toggle span {
        display: block;
        width: 24px;
        height: 2px;
        background: var(--text);
        transition: all var(--duration-base);
    }

    .mobile-menu-toggle.open span:nth-child(1) {
        transform: rotate(45deg) translate(4px, 4px);
    }

    .mobile-menu-toggle.open span:nth-child(2) {
        opacity: 0;
    }

    .mobile-menu-toggle.open span:nth-child(3) {
        transform: rotate(-45deg) translate(4px, -4px);
    }

    .nav-menu {
        position: fixed;
        top: 64px;
        left: 0;
        right: 0;
        bottom: 0;
        background: var(--bg);
        flex-direction: column;
        padding: var(--space-4);
        transform: translateX(-100%);
        transition: transform var(--duration-base) ease;
    }

    .nav-menu.open {
        transform: translateX(0);
    }
}
```

---

## 6. 피드백 시스템

### 6.1 토스트 알림
```css
/* 알림: 화면 아래 가운데. 성공·주의·정보는 3초 뒤 사라지고, 실패 알림은 사라지지 않음 */
.toast-container {
    position: fixed;
    bottom: var(--space-6);
    left: 50%;
    transform: translateX(-50%);
    z-index: 9999;
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: var(--space-3);
}

/* 떠 있는 것이므로 그림자. 종류별 색 띠 없음 */
.toast {
    display: flex;
    align-items: flex-start;
    gap: var(--space-3);
    min-width: 300px;
    max-width: 450px;
    padding: var(--space-3) var(--space-4);
    color: var(--text);
    background: var(--bg);
    border: 1px solid var(--separator);  /* 판단: 어두운 화면에서 바탕과 구분 */
    border-radius: var(--radius-card);  /* 판단: 새 기준에 알림 모서리 값 없음 */
    box-shadow: var(--shadow-float);
    font-size: var(--font-size-body);
    line-height: var(--line-height-body);
    animation: fadeIn var(--duration-base) ease;
}

/* 종류는 기호와 글자로 나눔: 성공 ✓, 주의 '주의' 라벨 */
.toast-label {
    font-weight: var(--font-semibold);
    color: var(--text);
    white-space: nowrap;
}

/* 실패 알림: 빨강 글자로 원인과 할 일을 적음 */
.toast-error .toast-message {
    color: var(--danger);
}

.toast-close {
    margin-left: auto;
    background: none;
    border: none;
    color: var(--text-secondary);
    cursor: pointer;
}

.toast-close:hover {
    color: var(--text);
}
```

```html
<div class="toast toast-success" role="status">
    <span class="toast-label" aria-hidden="true">✓</span>
    <span class="toast-message">저장했습니다.</span>
</div>

<div class="toast toast-warning" role="status">
    <span class="toast-label">주의</span>
    <span class="toast-message">결측값 12개는 평균 계산에서 뺐습니다.</span>
</div>

<div class="toast toast-error" role="alert">
    <span class="toast-message">파일을 읽지 못했습니다. 엑셀(.xlsx) 파일인지 확인해 주세요.</span>
    <button class="toast-close" aria-label="닫기">...</button>
</div>

<div class="toast toast-info" role="status">
    <span class="toast-message">자료 240행을 불러왔습니다.</span>
</div>
```

- 성공·주의·정보 알림은 3초(3000 ms) 뒤 닫습니다.
- 실패 알림은 저절로 닫지 않습니다. 사용자가 닫기 버튼으로 닫습니다.

### 6.2 인라인 알림 (Alert)
```css
/* 인라인 알림: 색 상자 없이 한 줄 글자. 묶음은 여백으로 나눔 */
.alert {
    display: flex;
    align-items: baseline;
    gap: var(--space-2);
    margin-bottom: var(--space-4);
    color: var(--text);
    font-size: var(--font-size-body);
    line-height: var(--line-height-body);
}

/* ✓ 기호, '주의' 같은 글자 라벨 */
.alert-label {
    font-weight: var(--font-semibold);
    white-space: nowrap;
}

/* 오류: 빨강 글자. 흰 바탕 위에만 */
.alert-error {
    color: var(--danger);
}

/* .alert-success(✓ + 글자), .alert-warning('주의' + 이유 한 줄), .alert-info(글자만)는
   색을 따로 두지 않음 */
```

```html
<p class="alert alert-success"><span class="alert-label" aria-hidden="true">✓</span>저장했습니다.</p>
<p class="alert alert-warning"><span class="alert-label">주의</span>결측값 12개는 평균 계산에서 뺐습니다.</p>
<p class="alert alert-error" role="alert">파일을 읽지 못했습니다. 엑셀(.xlsx) 파일인지 확인해 주세요.</p>
<p class="alert alert-info">자료 240행을 불러왔습니다.</p>
```

- 노랑·주황은 쓰지 않습니다.
- 주의는 화면에만 보이고 내보내는 결과 파일에는 쓰지 않습니다.

### 6.3 진행률 표시
```css
/* 진행 막대: 1초 넘는 작업에 4px 막대 + 'n장 중 k장' 글자 */
.progress {
    height: 4px;
    background: var(--bg-tertiary);  /* 판단: 홈 색은 새 기준에 없음 */
    overflow: hidden;
}

.progress-bar {
    height: 100%;
    background: var(--accent-fill);
    transition: width var(--duration-base) ease;
}

.progress-label {
    margin-top: var(--space-2);
    font-size: var(--font-size-caption);
    line-height: var(--line-height-caption);
    color: var(--text-secondary);
    font-variant-numeric: tabular-nums;
}
```

```html
<div class="progress" role="progressbar" aria-valuemin="0" aria-valuemax="12" aria-valuenow="4">
    <div class="progress-bar" style="width: 33%"></div>
</div>
<p class="progress-label">12장 중 4장</p>
```

- 원형 진행 표시는 쓰지 않습니다.
- 어두운 화면에서는 막대 채움과 홈의 대비가 2.42:1입니다(9.3). 그래서 진행 정도를 'n장 중 k장' 글자로 꼭 함께 보여 줍니다.

### 6.4 스켈레톤 로딩
```css
/* 불러오는 동안의 자리: 단색 회색 면. 반짝이는 움직임 없음 */
.skeleton {
    background: var(--bg-secondary);
    border-radius: var(--radius-control);
}

.skeleton-text {
    height: 16px;
    margin-bottom: var(--space-2);
}

.skeleton-text:last-child {
    width: 60%;
}

.skeleton-avatar {
    width: 48px;
    height: 48px;
    border-radius: 50%;
}

.skeleton-image {
    width: 100%;
    height: 200px;
    border-radius: var(--radius-card);
}
```

- 1초 넘게 걸리는 작업은 스켈레톤 대신 진행 막대(6.3)를 씁니다.

### 6.5 Empty State
```css
/* 빈 상태: 할 일 한 문장을 가운데에. 큰 아이콘·이모지·일러스트 없음 */
.empty-state {
    text-align: center;
    padding: var(--space-12) var(--space-6);
    color: var(--text-secondary);
    font-size: var(--font-size-body);
    line-height: var(--line-height-body);
}
```

```html
<p class="empty-state">엑셀 파일을 여기에 끌어다 놓거나 파일 선택을 눌러 주세요.</p>
```

---

## 7. 모달 및 팝업

### 7.1 모달
```css
.modal-overlay {
    position: fixed;
    inset: 0;
    background: var(--scrim);  /* 확인 필요: 막 색 토큰은 새 기준에 아직 없음(부록) */
    display: flex;
    align-items: center;
    justify-content: center;
    z-index: 10000;
    opacity: 0;
    visibility: hidden;
    transition: opacity var(--duration-base) ease, visibility var(--duration-base) ease;
}

.modal-overlay.open {
    opacity: 1;
    visibility: visible;
}

/* 대화상자: 떠 있는 것이므로 그림자, 모서리 14px */
.modal {
    background: var(--bg);
    border-radius: var(--radius-dialog);
    box-shadow: var(--shadow-float);
    width: 90%;
    max-width: 500px;
    max-height: 90vh;
    overflow: hidden;
    transform: scale(0.9);
    transition: transform var(--duration-base) ease;
}

.modal-overlay.open .modal {
    transform: scale(1);
}

.modal-header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: var(--space-4) var(--space-6);
    border-bottom: 1px solid var(--separator);
}

/* 제목: 구역 제목 크기(판단) */
.modal-title {
    font-size: var(--font-size-section);
    line-height: var(--line-height-section);
    font-weight: var(--font-semibold);
    margin: 0;
}

/* 닫기: 선 아이콘 ×. 보이는 크기 32px, 터치 화면의 누르는 영역은 9.1 */
.modal-close {
    width: var(--control-height);
    height: var(--control-height);
    display: flex;
    align-items: center;
    justify-content: center;
    color: var(--text-secondary);
    background: none;
    border: none;
    border-radius: var(--radius-control);
    cursor: pointer;
    transition: background-color var(--duration-base);
}

.modal-close:hover {
    background: var(--bg-secondary);  /* 판단 */
}

.modal-body {
    padding: var(--space-6);
    overflow-y: auto;
    max-height: 60vh;
}

/* 아래쪽: 바탕 없이 위 1px 선. 안의 주 버튼은 하나 */
.modal-footer {
    display: flex;
    justify-content: flex-end;
    gap: var(--space-3);
    padding: var(--space-4) var(--space-6);
    border-top: 1px solid var(--separator);
}

/* 모달 크기 변형 */
.modal-sm { max-width: 350px; }
.modal-lg { max-width: 700px; }
.modal-xl { max-width: 900px; }
.modal-fullscreen {
    width: 100%;
    height: 100%;
    max-width: none;
    max-height: none;
    border-radius: 0;
}
```

### 7.2 확인 다이얼로그
```css
.dialog {
    text-align: center;
}

/* 아이콘: 색 아이콘을 쓰지 않음. 선 아이콘(--text) 또는 없음 */
.dialog-icon {
    width: 64px;
    height: 64px;
    margin: 0 auto var(--space-4);
    color: var(--text);
}

.dialog-message {
    font-size: var(--font-size-body);
    line-height: var(--line-height-body);
    color: var(--text-secondary);
    margin-bottom: var(--space-6);
}
```

- 위험 확인은 동사 버튼(예: 삭제)만 빨강으로 채웁니다(`.dialog .btn-danger`, 4.2).
- 취소는 보조 버튼으로 둡니다.

### 7.3 툴팁
```css
.tooltip-wrapper {
    position: relative;
    display: inline-block;
}

/* 떠 있는 것: 흰 바탕 + 검정 글자 + 1px 선 + 그림자(판단: 새 기준에 툴팁 항목 없음) */
.tooltip {
    position: absolute;
    bottom: 100%;
    left: 50%;
    transform: translateX(-50%) translateY(-8px);
    padding: var(--space-2) var(--space-3);
    background: var(--bg);
    color: var(--text);
    border: 1px solid var(--separator);
    box-shadow: var(--shadow-float);
    font-size: var(--font-size-caption);
    line-height: var(--line-height-caption);
    border-radius: var(--radius-control);
    white-space: nowrap;
    opacity: 0;
    visibility: hidden;
    transition: opacity var(--duration-fast) ease, visibility var(--duration-fast) ease;
    z-index: 1000;
}

/* 보일 때 위치를 움직이지 않음. 키보드 초점에도 보임 */
.tooltip-wrapper:hover .tooltip,
.tooltip-wrapper:focus-within .tooltip {
    opacity: 1;
    visibility: visible;
}

/* 툴팁 위치 변형 */
.tooltip.bottom {
    bottom: auto;
    top: 100%;
    transform: translateX(-50%) translateY(8px);
}
```

---

## 8. 테이블 및 데이터 표시

### 8.1 기본 테이블
```css
/* 감싸개: 묶음 모서리 12px. 머리글 고정이 이 상자 안에서 작동 */
.table-wrapper {
    overflow: auto;
    max-height: 70vh;  /* 높이는 앱에 맞춤 */
    border: 1px solid var(--separator);
    border-radius: var(--radius-card);
}

.table {
    width: 100%;
    border-collapse: collapse;
    font-size: var(--font-size-body);
    line-height: var(--line-height-body);
    color: var(--text);
}

/* 행 사이: 1px 가는 선 */
.table th,
.table td {
    padding: var(--space-3) var(--space-4);
    text-align: left;
    border-bottom: 1px solid var(--hairline);
}

/* 머리글: 회색 바탕 없이 12px 500 회색 글자, 한 줄, 고정. 단위는 머리글에 */
.table th {
    position: sticky;
    top: 0;
    background: var(--bg);  /* 고정된 머리글 아래로 지나가는 행을 가림 */
    font-size: var(--font-size-label);
    line-height: var(--line-height-label);
    font-weight: var(--font-medium);
    letter-spacing: var(--tracking-label);
    color: var(--text-secondary);
    white-space: nowrap;
}

/* 줄무늬를 쓸 때 */
.table-striped tbody tr:nth-child(even) {
    background: var(--bg-secondary);
}

.table tbody tr:hover {
    background: var(--bg-secondary);  /* 판단 */
}

/* 선택한 행: 옅은 틸블루, 글자는 --text 그대로 */
.table tbody tr.selected {
    background: var(--accent-tint);
}

.table tbody tr:last-child td {
    border-bottom: none;
}

/* 정렬 가능한 헤더 */
.table th.sortable {
    cursor: pointer;
    user-select: none;
}

/* 호버는 글자 색만 바꿈. 바탕은 --bg 그대로(--bg-tertiary 위 --text-secondary는 4.2:1, 9.3) */
.table th.sortable:hover {
    color: var(--text);
}

.table th.sortable::after {
    content: "↕";
    margin-left: var(--space-2);
    color: var(--text-tertiary);
}

.table th.sorted-asc::after {
    content: "↑";
    color: var(--text);
}

.table th.sorted-desc::after {
    content: "↓";
    color: var(--text);
}

/* 숫자 정렬 */
.table td.numeric {
    text-align: right;
    font-variant-numeric: tabular-nums;
}

/* 액션 컬럼 */
.table td.actions {
    text-align: right;
    white-space: nowrap;
}
```

- 단위는 값마다 붙이지 않고 머리글에 적습니다. 예: `길이(mm)`.
- 선택한 행 위에는 틸블루 작은 글자를 쓰지 않습니다(4.0:1, 9.3).

### 8.2 페이지네이션
```css
.pagination {
    display: flex;
    align-items: center;
    justify-content: center;
    gap: var(--space-1);
    margin-top: var(--space-6);
}

.pagination-item {
    min-width: var(--control-height);
    height: var(--control-height);
    display: flex;
    align-items: center;
    justify-content: center;
    border: 1px solid var(--separator);
    border-radius: var(--radius-control);
    background: var(--bg);
    color: var(--text);
    font-size: var(--font-size-body);
    font-variant-numeric: tabular-nums;
    cursor: pointer;
    transition: background-color var(--duration-fast);
}

.pagination-item:hover:not(.disabled):not(.active) {
    background: var(--bg-secondary);  /* 판단 */
}

/* 지금 쪽: 채우지 않고 1px 틸블루 테두리 + 글자 600 */
.pagination-item.active {
    border-color: var(--accent);
    color: var(--text);
    font-weight: var(--font-semibold);
}

.pagination-item.disabled {
    color: var(--text-tertiary);
    cursor: not-allowed;
}

.pagination-ellipsis {
    padding: 0 var(--space-2);
    color: var(--text-secondary);
}
```

---

## 9. 접근성 (Accessibility)

### 9.1 필수 접근성 체크리스트
```css
/* 포커스 표시 - 절대 숨기지 않음: 2px 틸블루 링, 2px 띄움 */
:focus-visible {
    outline: 2px solid var(--accent);
    outline-offset: 2px;
}

/* 스크린리더 전용 텍스트 */
.sr-only {
    position: absolute;
    width: 1px;
    height: 1px;
    padding: 0;
    margin: -1px;
    overflow: hidden;
    clip: rect(0, 0, 0, 0);
    white-space: nowrap;
    border: 0;
}

/* 모션 감소 설정 존중 */
@media (prefers-reduced-motion: reduce) {
    *,
    *::before,
    *::after {
        animation-duration: 0.01ms !important;
        animation-iteration-count: 1 !important;
        transition-duration: 0.01ms !important;
    }
}

/* 고대비 설정: 토큰 값끼리만 바꿔 끼움(판단, 새 기준에 고대비 규칙 없음) */
@media (prefers-contrast: more) {
    :root {
        --separator: var(--text);
        --text-secondary: var(--text);
    }
}

/* 터치 화면: 보이는 크기는 그대로 두고 누르는 영역만 44px로 넓힘(판단) */
@media (pointer: coarse) {
    .btn,
    .modal-close,
    .pagination-item,
    .tag-remove {
        position: relative;
    }

    .btn::before,
    .modal-close::before,
    .pagination-item::before,
    .tag-remove::before {
        content: "";
        position: absolute;
        top: 50%;
        left: 50%;
        width: max(100%, var(--touch-target));
        height: max(100%, var(--touch-target));
        transform: translate(-50%, -50%);
    }
}
```

- 버튼·입력의 보이는 높이는 32 px입니다(docs/DESIGN.md 6장). 44 px는 터치 화면에서 누르는 영역으로만 남깁니다.
- 참고: WCAG 2.2 2.5.8(AA)의 최소 누르는 크기는 24 px이고, 44 px는 2.5.5(AAA) 기준입니다.

### 9.2 ARIA 속성 가이드
```html
<!-- 버튼 -->
<button aria-label="메뉴 열기" aria-expanded="false">
    <svg>...</svg>
</button>

<!-- 모달 -->
<div role="dialog" aria-modal="true" aria-labelledby="modal-title">
    <h2 id="modal-title">제목</h2>
</div>

<!-- 알림 -->
<div role="alert" aria-live="polite">
    저장되었습니다.
</div>

<!-- 탭 -->
<div role="tablist">
    <button role="tab" aria-selected="true" aria-controls="panel-1">탭 1</button>
</div>
<div role="tabpanel" id="panel-1" aria-labelledby="tab-1">내용</div>

<!-- 로딩 -->
<button aria-busy="true" aria-describedby="loading-message">
    <span id="loading-message" class="sr-only">처리 중...</span>
</button>
```

### 9.3 색상 대비 (WCAG 2.x, docs/DESIGN.md 2.3)

WCAG 2.x 상대 휘도 식으로 계산한 값입니다. 기준은 작은 글자 4.5:1, 큰 글자(24 px, 굵게 18.7 px 이상)·아이콘·선·점 3:1입니다(WCAG 2.2의 1.4.3 글자, 1.4.11 비글자).

| 조합 | 밝은 화면 | 어두운 화면 |
|---|---|---|
| 본문 글자 / 바탕 | 17.0 | 17.0 |
| 보조 글자 / 바탕 | 5.2 | 7.7 |
| 보조 글자 / 회색 면 | 4.7 | 6.3 |
| 틸블루 글자 / 바탕 | 4.7 (`#017F97`) | 5.5 (`#00A1B8`) |
| 흰 글자 / 틸블루 채움 `#017F97` | 4.7 | 4.7 |
| 흰 글자 / 눌림 `#01697D` | 6.3 | 6.3 |
| 오류 빨강 / 바탕 | 4.5 | 5.8 |
| 본문 글자 / 선택 행 | 14.6 | 12.7 |

계산에서 나온 제약(docs/DESIGN.md 2.3)
- 틸블루 작은 글자는 흰 바탕 위에만 씁니다. 회색 면(`--bg-secondary`) 위 4.2:1, 선택 행 위 4.0:1로 모자라므로 그 위에는 아이콘·굵은 큰 글자만 씁니다. 선택 행의 글자는 검정 그대로 둡니다.
- 오류 빨강도 흰 바탕 위에만 씁니다(회색 면 위 4.1:1).
- 구획 버튼 바탕(`--bg-tertiary`) 위 글자는 `--text`를 씁니다(`--text-secondary`는 4.2:1).
- 어두운 화면에서 `#017F97`을 글자로 쓰면 3.6:1입니다. 그래서 글자·아이콘은 `#00A1B8`을 씁니다. `#00A1B8`으로 버튼을 채우면 흰 글자가 3.1:1이라 채움은 `#017F97` 그대로 둡니다.
- `--text-tertiary`는 흰 바탕 3.3:1이라 자리표시·비활성 글자에만 씁니다.

이 문서에서 더 계산한 조합(같은 식, 2026-12-08)

| 조합 | 밝은 화면 | 어두운 화면 | 쓰인 곳 |
|---|---|---|---|
| 본문 글자 / 구획 버튼 바탕 `--bg-tertiary` | 13.55 | 11.35 | 구획 버튼, 사이드바 선택, 보조 버튼 호버 |
| 본문 글자 / 회색 면 `--bg-secondary` | 15.25 | 13.94 | 보조 버튼, 회색 면 카드 |
| 보조 글자 / 옅은 틸블루 `--accent-tint` | 4.47 | 5.76 | 끌어 올린 영역의 안내 글자 → `--text`로 바꿈(3.3) |
| 진행 막대 채움 / 홈 `--bg-tertiary` | 3.73 | 2.42 | 진행 막대 → 'n장 중 k장' 글자를 함께 씀(6.3) |
| `--bg` 글자 / 빨강 채움 `--danger` | 4.53 | 5.79 | 확인 대화상자의 위험 버튼(4.2) |
| 흰 글자 / 어두운 화면 빨강 `#FF6165` | — | 2.94 | 쓰지 않음(그래서 위 줄처럼 `--bg` 글자) |
| 띠 글자 / 띠 `--on-band` / `--band` | 17.01 | 13.94 | 머리 띠(5.1) |
| 비활성 글자 / 틸블루 채움 | 1.44 | 1.44 | 주 버튼 비활성 → 확인 필요(4.2) |
| 구분선 / 바탕 `--separator` / `--bg` | 1.52 | 1.86 | 입력 테두리, ○ 끝남 기호 → 확인 필요(부록) |
| 정렬 기호 ↕ `--text-tertiary` / 바탕 `--bg` | 3.26 | 5.22 | 표 정렬 머리글(8.1) |
| 정렬 기호 ↕ `--text-tertiary` / `--bg-tertiary` | 2.60 | 3.48 | 쓰지 않음(그래서 정렬 머리글 호버 때 바탕을 바꾸지 않음, 8.1) |

---

## 10. 반응형 디자인

### 10.1 브레이크포인트 전략
```css
/* Mobile First 접근법 */

/* 기본: 모바일 (0 - 575px) */
.container {
    padding: 0 var(--space-4);
}

/* 모바일 가로 (576px - 767px) */
@media (min-width: 576px) {
    .container {
        max-width: 540px;
    }
}

/* 태블릿 (768px - 991px) */
@media (min-width: 768px) {
    .container {
        max-width: 720px;
        padding: 0 var(--space-6);
    }

    .hide-tablet-up { display: none; }
    .show-tablet-up { display: block; }
}

/* 데스크톱 (992px - 1199px) */
@media (min-width: 992px) {
    .container {
        max-width: 960px;
    }
}

/* 대형 데스크톱 (1200px+) */
@media (min-width: 1200px) {
    .container {
        max-width: 1140px;
        padding: 0 var(--space-8);
    }
}
```

### 10.2 반응형 유틸리티
```css
/* 표시/숨김 */
.hide-mobile { display: none; }
.show-mobile { display: block; }

@media (min-width: 768px) {
    .hide-mobile { display: block; }
    .show-mobile { display: none; }
    .hide-desktop { display: none; }
    .show-desktop { display: block; }
}

/* 반응형 그리드 */
.grid {
    display: grid;
    gap: var(--space-4);
    grid-template-columns: 1fr;
}

@media (min-width: 576px) {
    .grid-2 { grid-template-columns: repeat(2, 1fr); }
}

@media (min-width: 768px) {
    .grid-3 { grid-template-columns: repeat(3, 1fr); }
}

@media (min-width: 992px) {
    .grid-4 { grid-template-columns: repeat(4, 1fr); }
}
```

---

## 11. 마이크로인터랙션

### 11.1 호버 효과
```css
/* 호버는 색만 바꿈. 떠오르기·그림자 더하기 없음 */
.card-interactive {
    transition: background-color var(--duration-base) ease;
}

.card-interactive:hover {
    background: var(--bg-secondary);  /* 판단: 표 행 호버와 같게 */
}
```

- 버튼 물결(ripple) 효과는 쓰지 않습니다. 그라데이션을 쓰는 장식입니다.

### 11.2 전환 애니메이션
```css
/* 페이드 인 */
@keyframes fadeIn {
    from { opacity: 0; }
    to { opacity: 1; }
}

/* 슬라이드 업 */
@keyframes slideUp {
    from {
        opacity: 0;
        transform: translateY(20px);
    }
    to {
        opacity: 1;
        transform: translateY(0);
    }
}

/* 확대 */
@keyframes zoomIn {
    from {
        opacity: 0;
        transform: scale(0.9);
    }
    to {
        opacity: 1;
        transform: scale(1);
    }
}

/* 적용: 150~200ms */
.animate-fade-in { animation: fadeIn var(--duration-base) ease; }
.animate-slide-up { animation: slideUp var(--duration-base) ease; }
.animate-zoom-in { animation: zoomIn var(--duration-base) ease; }
```

---

## 12. 특수 컴포넌트

### 12.1 검색 결과 하이라이트
```css
/* 노랑 바탕 대신 글자 굵기로(판단: 위계는 글자로) */
.highlight {
    background: none;
    color: var(--text);
    font-weight: var(--font-semibold);
}
```

### 12.2 뱃지 (태그·상태 기호)
```css
/* 태그: 알약형, 1px 틸블루 테두리 + 틸블루 글자, 바탕 없음. 흰 바탕 위에만 */
.badge {
    display: inline-flex;
    align-items: center;
    padding: 0 var(--space-2);
    font-size: var(--font-size-note);
    line-height: var(--line-height-note);
    font-weight: var(--font-medium);
    color: var(--accent);
    background: none;
    border: 1px solid var(--accent);
    border-radius: var(--radius-pill);
}

/* 상태 기호: ● 해당·진행, ◐ 유지, ○ 끝남. 글자 라벨과 함께 씀 */
.status::before {
    margin-right: var(--space-1);
}

.status-on::before {
    content: "●";
    color: var(--accent);
}

.status-hold::before {
    content: "◐";
    color: var(--text-tertiary);
}

.status-off {
    color: var(--text-tertiary);  /* 끝난 항목은 글자도 흐리게 */
}

.status-off::before {
    content: "○";
    color: var(--separator);
}

/* 숫자 표시: 빨강 채움 대신 굵은 숫자(판단: 빨강은 강조에 쓰지 않음) */
.badge-count {
    font-size: var(--font-size-note);
    line-height: var(--line-height-note);
    font-weight: var(--font-semibold);
    color: var(--text);
    font-variant-numeric: tabular-nums;
}
```

```html
<span class="badge">KASP</span>
<span class="status status-on">진행</span>
<span class="status status-hold">유지</span>
<span class="status status-off">끝남</span>
```

- 성공·경고·위험 같은 색 바탕 뱃지는 쓰지 않습니다. 상태는 위 기호와 글자로 나타냅니다.

### 12.3 아바타
```css
/* 판단: 새 기준에 아바타 항목 없음. 회색 면 + 검정 글자 */
.avatar {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    border-radius: 50%;
    background: var(--bg-secondary);
    color: var(--text);
    font-weight: var(--font-medium);
    overflow: hidden;
}

.avatar-sm { width: 32px; height: 32px; font-size: var(--font-size-label); }
.avatar-md { width: 40px; height: 40px; font-size: var(--font-size-body); }
.avatar-lg { width: 56px; height: 56px; font-size: var(--font-size-section); }

.avatar img {
    width: 100%;
    height: 100%;
    object-fit: cover;
}
```

### 12.4 태그 입력
```css
/* 감싸개: 입력 상자와 같은 모양 */
.tag-input-wrapper {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: var(--space-2);
    padding: var(--space-1) var(--space-2);
    background: var(--bg);
    border: 1px solid var(--separator);
    border-radius: var(--radius-control);
    min-height: var(--control-height);
}

/* 태그: 12.2 .badge와 같은 모양 */
.tag {
    display: inline-flex;
    align-items: center;
    gap: var(--space-1);
    padding: 0 var(--space-2);
    font-size: var(--font-size-note);
    line-height: var(--line-height-note);
    font-weight: var(--font-medium);
    color: var(--accent);
    border: 1px solid var(--accent);
    border-radius: var(--radius-pill);
}

/* 지우기 ×: 선 아이콘 */
.tag-remove {
    width: 16px;
    height: 16px;
    display: flex;
    align-items: center;
    justify-content: center;
    color: var(--accent);
    background: none;
    border: none;
    cursor: pointer;
    border-radius: 50%;
}

.tag-remove:hover {
    background: var(--bg-tertiary);  /* 판단 */
}
```

---

## 13. 인쇄 스타일

docs/DESIGN.md 10장(인쇄물·PDF)에 맞춥니다. 화면을 인쇄할 때는 흑백으로 둡니다.

```css
/* 쪽: A4, 여백 위·좌·우 16mm, 아래 18mm */
@page {
    size: A4;
    margin: 16mm 16mm 18mm;
}

@media print {
    /* 불필요한 요소 숨김 */
    .no-print,
    .header,
    .sidebar,
    .footer,
    .btn,
    .modal-overlay {
        display: none !important;
    }

    /* 배경 제거: 흰 종이에 검정 글자, 그림자 없음 */
    * {
        background: white !important;
        color: black !important;
        box-shadow: none !important;
    }

    /* 본문: Pretendard 9.6pt, 줄 높이 1.45 */
    body {
        font-family: var(--font-primary);
        font-size: 9.6pt;
        line-height: 1.45;
    }

    /* 링크 URL 표시: 8.8pt 회색(11px보다 작게 하지 않음) */
    a[href]::after {
        content: " (" attr(href) ")";
        font-size: 8.8pt;
        color: var(--text-secondary);
    }

    /* 페이지 나누기 */
    .page-break {
        break-after: page;
    }

    /* 구분 제목만 쪽 끝에 남지 않게 */
    h1, h2, h3 {
        break-after: avoid;
    }

    /* 작은 묶음은 쪽 사이에서 나누지 않음 */
    .card, table, figure {
        break-inside: avoid;
    }
}
```

- 상태는 색 대신 ● ◐ ○ 기호(12.2)로 나타내므로 흑백으로 인쇄해도 구분됩니다.
- 개인용 정리 문서(목록·체크리스트·일정표)를 PDF로 따로 만들 때는 docs/DESIGN.md 10장의 표지 머리·구역 머리·목록 행 규칙을 따릅니다. 만드는 방법은 HTML·CSS를 Chrome(또는 Edge) 헤드리스로 PDF 인쇄하는 것입니다.
- 보고서·공문·논문 그림에는 이 인쇄 스타일을 쓰지 않습니다. 기관 서식과 학술지 규정을 따릅니다.

---

## 14. 실무 체크리스트

### 개발 전 체크
- [ ] 토큰 블록(1.1)을 원문(docs/DESIGN.md 2.1)과 같게 넣었는지
- [ ] 색상 대비 검사 (WCAG AA 이상, 9.3)
- [ ] 브레이크포인트 결정
- [ ] 글꼴 파일을 프로젝트 안에 넣었는지(웹 글꼴 링크 없음)

### 컴포넌트별 체크
- [ ] 터치 화면에서 누르는 영역 44px (보이는 높이는 32px, 9.1)
- [ ] 포커스 상태 명확히 표시
- [ ] 로딩/에러/빈 상태 디자인
- [ ] 키보드 네비게이션 지원

### 최종 체크
- [ ] 모바일/태블릿/데스크톱 테스트
- [ ] 스크린리더 테스트
- [ ] 느린 네트워크 환경 테스트
- [ ] 인쇄 미리보기 확인

### 화면 확인 (docs/DESIGN.md 8장)
화면을 고칠 때마다 앱을 띄워 밝은 화면과 어두운 화면을 캡처하고 docs/DESIGN.md와 비교합니다. 창 폭은 3단 화면 1100·1440·1920 px, 단일 열 도구 390·860·1440 px입니다.

- [ ] 틸블루로 채운 버튼이 한 화면에 하나인가(켜진 토글·진행 막대 제외)
- [ ] 틸블루·빨강·회색 단계 말고 다른 색이 없는가(사진과 사진 위 색 범주 표시 제외)
- [ ] 그라데이션, 글자 그림자, 색 띠, 이모지가 없는가
- [ ] 호버·선택·눌림 상태에서도 글자가 읽히는가(9.3의 제약)
- [ ] 값 몇 개를 상자·칩에 넣지 않았는가
- [ ] 한글이 잘리거나 넘치지 않는가, 기울임꼴이 없는가
- [ ] 키보드만으로 주 흐름(파일 열기 → 실행 → 내보내기)이 되는가

자동 점검(하나라도 걸리면 고칩니다)
- 토큰 블록 밖에 색 값(`#RRGGBB`, `rgb(`, `rgba(`, `hsl(`)이 있으면 실패.
- `linear-gradient`, `radial-gradient`, `text-shadow`가 있으면 실패.

---

## 부록. 옛 기준에서 바뀐 것

옛 기준은 DMRT 스타일(진한 녹색 바탕, 상태 색 넷, KoPub Dotum 화면 글꼴)이었습니다. 새 기준과 부딪히는 규칙은 새 기준으로 바꿨습니다. 아래 표의 까닭·근거 칸에 적은 번호는 docs/DESIGN.md의 장 번호입니다.

### 변수 이름

| 옛 변수 | 새 토큰 | 까닭 |
|---|---|---|
| `--primary-dark` (진한 녹색) | 쓰임별로 나눔. 주 버튼 → `--accent-fill`, 머리 영역 → `--bg` + 아래 1 px `--separator`, 글자 → `--text` | 진한 녹색 바탕을 쓰지 않음(머리말, 1장) |
| `--primary-main` | 글자·선·초점 링 → `--accent`, 채움 → `--accent-fill` | 2.1, 2.2 |
| `--primary-light` | 선택한 행·끌어 올린 영역만 `--accent-tint`. 그 밖은 바탕 없음 또는 `--bg-secondary` | 옅은 틸블루는 평소 바탕에 쓰지 않음(2.2) |
| `--bg-page`, `--bg-input` | `--bg` | 2.1 |
| `--bg-card` | `--bg` + 1 px `--separator`, 또는 `--bg-secondary` | 카드에 그림자 대신 선·면(4장) |
| `--text-primary` | `--text` | 2.1 |
| `--text-secondary` | `--text-secondary`(값이 바뀜) | 2.1 |
| `--text-placeholder`, `--text-disabled` | `--text-tertiary` | 2.1, 6장 비활성 |
| `--border-default` | 구분선·테두리 → `--separator`, 목록·표 행 사이 → `--hairline` | 2.1, 6장 표 |
| `--border-focus` | `--accent` (2 px 링) | 6장 초점 |
| `--error`, `--border-error` | `--danger` (글자에만, 흰 바탕 위에만) | 2.2, 2.3 |
| `--success`, `--warning`, `--info` | 없음. ✓와 글자, '주의' 라벨, 색 없는 글자 | 성공·주의용 색을 따로 두지 않음(2.2) |
| `--font-primary` (KoPub Dotum) | Pretendard 대체 순서(1.2) | 3장. KoPub돋움은 파일로 내보내는 그림에만 |
| `--text-xs`~`--text-3xl` (12~30 px) | 12 → `--font-size-label`, 14 → `--font-size-body`·`--font-size-control`, 16(본문) → 14, 18·20 → `--font-size-section`(16), 24·30 → `--font-size-title`(22) | 3장 크기표 |
| `--font-light` (300) | 없음 | 화면에서 300 이하를 쓰지 않음(3장) |
| `--leading-*` (1.25·1.5·1.75) | 크기마다 정한 줄 높이 `--line-height-*` | 3장 크기표 |
| `--space-5`·`--space-10`·`--space-16` (20·40·64 px) | 16 또는 24, 32 또는 48, 48 | 간격은 4·8·12·16·24·32·48 px만(4장) |

### 규칙

| 옛 규칙 | 새 규칙 | 근거 |
|---|---|---|
| 머리 영역·모바일 메뉴를 진한 녹색으로 채움 | 흰 바탕 + 큰 제목 + 아래 1 px 선. 띠가 꼭 필요할 때만 `--band` | 1장, 5장 |
| 녹색·틸블루 채운 버튼 둘, 빨강 채운 위험 버튼 | 틸블루 채운 주 버튼 하나. 옛 Secondary·Outline → 보조 버튼, Ghost → 글자 버튼, 위험 → 빨강 글자 버튼 | 1장, 6장 |
| 드롭다운·쪽 번호 선택을 틸블루로 채움 | ✓ 또는 1 px 틸블루 테두리 | 2.2, 8장 1번 |
| 상태 색 상자 알림, 색 띠 토스트, 색 바탕 뱃지 | 상자 없이 한 줄 글자, 기호(✓ ● ◐ ○), '주의' 라벨 | 1장, 2.2, 6장 |
| 오른쪽 위 토스트, 모두 저절로 닫힘 | 아래 가운데, 3초 뒤 닫힘, 실패 알림은 닫지 않음 | 6장 알림 |
| 필수 표시·숫자 뱃지·입력 오류 테두리에 빨강 | 빨강은 오류 문구와 되돌릴 수 없는 동작의 글자에만 | 2.2 |
| 노랑 검색 강조, 노랑 경고 아이콘 | 굵기 600, 선 아이콘 | 6장 주의, 1장 위계는 글자로 |
| 카드·머리 영역·버튼 호버에 그림자, 떠오르는 호버 | 그림자는 떠 있는 것에만, 호버는 색만 | 4장 |
| 스켈레톤 반짝임 그라데이션, 버튼 물결 효과 | 단색 회색 면, 물결 없음 | 1장 단색, 8장 자동 점검 |
| 0.3~0.5초 전환, 1.5초 무한 반짝임 | 150~200 ms | 4장 움직임 |
| 본문 16 px, 자리표시 기울임, ▼ 10 px | 본문 14 px, 기울임 없음, 11 px 이상 | 3장 |
| 모서리 2·4·6·8·10·12 px 혼용 | 버튼·입력 8, 카드·묶음 12, 대화상자 14, 태그 999 | 4장 |
| 입력·버튼 최소 높이 44 px, 버튼 36·44·52 px | 보이는 높이 32 px(단일 열 도구 주 버튼 40 px). 44 px는 터치 화면의 누르는 영역으로만 | 6장, 판단 |
| 밑줄 탭(틸블루 글자) | 구획 버튼(회색 바탕, 선택 칸 흰색). 밑줄형은 선만 틸블루 | 6장 |
| 사이드바 선택: 옅은 틸블루 + 틸블루 글자 + 3 px 선 | 회색 단계 면 + 글자 600 | 2.3, 4장 선 |
| 원형 진행, 8 px 진행 막대 | 4 px 진행 막대 + 'n장 중 k장' | 6장 진행 |
| 큰 아이콘·이모지 빈 상태 | 할 일 한 문장 | 6장 빈 상태 |
| 대비 예시(옛 색)와 '18px 이상 또는 14px 볼드' | docs/DESIGN.md 2.3 표, 큰 글자 24 px·굵게 18.7 px | 2.3 |
| 고대비 설정 `prefers-contrast: high`(지금 표준에 없는 값)에 토큰 밖 색 | `prefers-contrast: more`에 토큰끼리 바꿔 끼움 | 2.1, 판단 |
| 인쇄 `page-break-*` | `break-after`·`break-inside`, A4·여백·9.6pt | 10장 |

### 확인이 필요한 곳

새 기준에 값이 없거나 새 기준 안에서 서로 맞지 않는 곳입니다. 이 문서에서는 `판단`이라고 적고 기존 토큰을 다시 썼습니다. 새 색 값은 짓지 않았습니다. 괄호 안 번호는 이 문서의 절 번호입니다.

- 대화상자 뒤 막(scrim) 색: 토큰이 없습니다. 정하면 토큰 블록에 `--scrim` 같은 이름으로 넣습니다(7.1).
- 주 버튼 비활성: 새 기준 6장대로면 회색 글자 / 틸블루 채움이 1.44:1입니다(4.2).
- 입력 테두리 `--separator`: 흰 바탕 1.52:1이라 선 3:1에 못 미칩니다. 새 기준 6장대로 두었습니다(3.1, 9.3).
- 상태 기호 ○(`--separator`): 같은 까닭으로 1.52:1입니다. 글자도 흐리게 해 함께 알립니다(12.2).
- 어두운 화면 진행 막대: 채움 / 홈 2.42:1입니다. 'n장 중 k장' 글자를 함께 씁니다(6.3).
- 값 몇 개 표시의 항목 사이 28 px: 새 기준 4장의 간격 목록(4·8·12·16·24·32·48)에 없습니다.
- 활성 탭 표시: 새 기준 2.2는 틸블루 자리로 적었습니다. 새 기준 6장 구획 버튼은 글자를 모두 `--text`로 적었습니다. 이 문서는 구획 버튼을 기본으로 했습니다(5.3).
- 입력 오류 때 테두리: 빨강으로 바꾸지 않았습니다. 새 기준 2.2 '쓰는 곳'에 없기 때문입니다(3.1).
- 44 px 누르는 영역, 고대비 설정, 툴팁·아바타·호버 색: 새 기준에 규칙이 없어 판단으로 정했습니다(9.1, 7.3, 12.3).
