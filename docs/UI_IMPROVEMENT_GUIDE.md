# UI 개선 가이드

화면·문서·그림은 `plantimg/docs/DESIGN.md`(디자인 기준 — 애플식 흑백 + 틸블루 하나)를 따릅니다. 색은 토큰만 쓰고 강조색은 틸블루 `#017F97` 하나입니다.

이 문서는 기존 웹 앱들을 새 디자인 기준과 DESIGN_SYSTEM.md 표준에 맞게 개선하기 위한 가이드입니다.

### 개선 목표(순서대로)

1. 새 기준(`plantimg/docs/DESIGN.md`)으로 옮기기: 색은 2.1 토큰만 쓰고, 진한 녹색 바탕·그라데이션·글자 그림자·이모지를 없애고, 글꼴은 Pretendard를 인터넷 없이 씁니다(3.1).
2. 구성 요소를 `docs/DESIGN_SYSTEM.md`와 `docs/COMPONENT_PATTERNS.md`로 통일합니다.
3. 접근성과 피드백(토스트, 로딩, 빈 상태)을 보강합니다.

---

## 1. 현황 요약

1장 표와 2장의 현재 상태·평가 문장(예: '변수명만 표준화하면 됨', '대부분 표준과 유사')은 2024-12-24에 옛 기준(DMRT 변수 체계)으로 적은 기록입니다. 여기서 '표준'은 옛 변수 체계를 뜻합니다. 새 기준으로는 다시 평가하지 않았습니다. 새 기준에서는 변수명만 바꿔서는 끝나지 않습니다(3.1).

### 1.1 CSS 변수 사용 패턴별 분류

| 분류 | 앱 | 개선 필요도 |
|------|-----|-----------|
| **✅ 완전 준수** | molecular_marker_designer, data_format_converter | 없음 |
| **🔷 부분 준수** | index, field_environment, rapdb_browser, gene_database, data_sharing, image_phenotyping | 낮음 |
| **🔶 레거시 변수** | createphenotypingform, DMRT_분석기 | 중간 |
| **🔷 DMRT 프리픽스** | rice_breeding, presentation_system | 낮음 |
| **🔴 개별 스타일** | kasp, gel_analyzer, kasp_multi_gene, HRMguide, HRMguideslide | 높음 |

---

## 2. 우선순위별 개선 목록

### 2.1 높은 우선순위 (메인 도구)

#### 1. `kasp.html` - KASP 분석기
**현재 상태:**
- 자체 CSS 변수 체계 (--primary-dark, --primary, --primary-light)
- 색상값은 표준과 일치하나 변수명 불일치
- 토스트 알림 미적용

**개선 항목:**
- [ ] 새 기준(`plantimg/docs/DESIGN.md`)으로 옮기기(3.1)
- [ ] CSS 변수를 새 토큰으로 바꾸기(3.1 표, 쓰인 곳마다)
- [ ] 토스트 알림 시스템 추가
- [ ] 폼 요소 상태 스타일 (focus, error) 강화: 초점은 2 px `--accent` 링, 오류는 입력 아래 `--danger` 문구
- [ ] 접근성 속성 (ARIA) 추가
- [ ] KASP 산점도를 기준 9장의 고정 규칙으로 맞추기

#### 2. `gel_analyzer.html` - Gel 이미지 분석기
**현재 상태:**
- kasp.html과 유사한 변수 체계
- 파일 업로드 영역 스타일 개선 필요

**개선 항목:**
- [ ] 새 기준(`plantimg/docs/DESIGN.md`)으로 옮기기(3.1)
- [ ] CSS 변수를 새 토큰으로 바꾸기(3.1 표)
- [ ] 파일 드래그앤드롭 영역 UI 개선: 2 px 점선 `--separator`, 파일을 끌어 올렸을 때만 `--accent` 테두리 + `--accent-tint` 바탕
- [ ] 로딩 상태 표시 강화: 1초 넘는 작업은 4 px 진행 막대 + 'n장 중 k장'
- [ ] 결과 테이블 스타일 통일(기준 6장 표)

#### 3. `createphenotypingform.html` - 표현형 조사
**현재 상태:**
- 레거시 변수 사용 (--accent-1~7)
- 대규모 앱 (389K)

**개선 항목:**
- [ ] 새 기준(`plantimg/docs/DESIGN.md`)으로 옮기기(3.1)
- [ ] `--accent-*`를 새 토큰으로 바꾸기(3.1 표). `--accent-1`·`--accent-2`는 대응 토큰이 없어 쓰인 곳마다 고릅니다
- [ ] 탭 네비게이션 스타일 표준화: 구획 버튼·탭(COMPONENT_PATTERNS 1장)
- [ ] 모달 스타일 통일
- [ ] 인쇄 스타일 개선
- 라벨 출력 탭은 기능이 동결돼 있습니다. 색(컬러칩)만 바꿉니다(CLAUDE.md '라벨 출력').

### 2.2 중간 우선순위

#### 4. `DMRT_분석기_v4_6.html`
- [ ] 새 기준(`plantimg/docs/DESIGN.md`)으로 옮기기(3.1)
- [ ] `--accent-*`를 새 토큰으로 바꾸기(3.1 표)
- [ ] 그룹 색을 기준 9장의 틸블루 단계(`#017F97` → `#00A1B8` → `#54B7C6` → `#8DCCD3`)로 바꾸기. 단계가 모자라면 마커 모양으로 구분하고, 연한 두 단계에는 0.5 pt 검은 테두리를 둡니다
- [ ] 차트 영역 반응형 개선

#### 5. `HRMguide.html` & `HRMguideslide.html`
- [ ] 새 기준(`plantimg/docs/DESIGN.md`)으로 옮기기(3.1)
- [ ] 변수를 새 토큰으로 바꾸기(3.1 표)
- [ ] 슬라이드 네비게이션 UI 개선

#### 6. `kasp_multi_gene_analyzer.html`
- [ ] 새 기준(`plantimg/docs/DESIGN.md`)으로 옮기기(3.1)
- [ ] kasp.html과 통일된 스타일 적용
- [ ] KASP 산점도를 기준 9장의 고정 규칙으로 맞추기

### 2.3 낮은 우선순위

#### 7. `index.html` (메인 포털)
- 현재 잘 동작하며, 스타일도 일관성 있음
- 변수명만 표준화하면 됨
- [ ] 새 기준(`plantimg/docs/DESIGN.md`)으로 옮기기(3.1)
- [ ] `--primary`는 쓰인 곳마다 나누기: 머리 영역 바탕은 `--bg` + 아래 1 px `--separator`, 주 버튼 바탕은 `--accent-fill`, 글자는 `--text`
- [ ] `--secondary`는 글자·선이면 `--accent`, 채움이면 `--accent-fill`로 바꾸기

#### 8. 기타 앱들
- field_environment, rapdb_browser, gene_database, data_sharing, image_phenotyping
- 대부분 표준과 유사하므로 점진적 개선
- [ ] 새 기준(`plantimg/docs/DESIGN.md`)으로 옮기기(3.1)

---

## 3. 개선 작업 가이드

### 3.1 CSS 변수 마이그레이션

새 기준에서는 옛 변수 이름을 새 이름으로 바꾸는 것만으로는 끝나지 않습니다. 옛 진한 녹색 하나가 머리 띠 바탕과 주 버튼에 함께 쓰였는데, 새 기준에서는 둘이 다른 토큰이기 때문입니다. 아래 순서로 옮깁니다.

1. `<style>` 맨 위 `:root`에 기준 2.1의 토큰 블록(밝은 화면 + 어두운 화면)을 그대로 복사해 넣습니다. 값은 고치지 않습니다.
2. 새 토큰과 이름이 같은 옛 정의(`--text`, `--text-secondary`, `--bg`, `--bg-secondary`, `--accent`, `--danger`)를 지웁니다. 같은 `:root`에서 뒤에 적은 정의가 이기므로, 남겨 두면 새 값이 덮입니다.
3. 대부분 한 가지로 쓰인 옛 변수는 아래 별칭으로 잠시 이어 둡니다. 아래 표대로 쓰인 곳을 고친 뒤 별칭을 지웁니다.
4. `--primary-dark`·`--accent-7`·`--primary`처럼 쓰인 곳에 따라 토큰이 갈리는 옛 변수는 별칭을 걸지 않고 쓰인 곳마다 고칩니다(아래 표).
5. 그라데이션, 글자 그림자, Google Fonts 링크를 지웁니다.
6. 화면 글꼴은 `"Pretendard", "Apple SD Gothic Neo", "Malgun Gothic", "Noto Sans KR", sans-serif`로 둡니다. 글꼴 파일은 프로젝트 안에 넣어 인터넷 없이 씁니다(기준 3장).
7. 밝은 화면과 어두운 화면을 캡처해 기준 8장의 7가지 점검과 자동 점검을 합니다.

옮기는 동안만 두는 별칭:

```css
:root {
    /* 이 위에 기준 2.1의 토큰 블록을 그대로 둡니다 */

    /* 옛 변수 → 새 토큰(옮기는 동안만 둡니다) */
    /* 틸블루 세 별칭: 버튼 채움에 쓴 곳은 var(--accent-fill)로 고칩니다.
       어두운 화면의 --accent로 채우면 흰 글자가 3.1:1입니다(기준 2.3) */
    --primary-main:   var(--accent);
    --accent-6:       var(--accent);
    --secondary:      var(--accent);
    --error:          var(--danger);
    --text-primary:   var(--text);
    --border-color:   var(--separator);    /* 목록·표 행 사이는 --hairline으로 고칩니다 */
    --border-default: var(--separator);
}
```

쓰인 곳마다 고칠 옛 변수:

| 옛 변수 | 새 토큰 |
|------|------|
| `--primary-dark`, `--accent-7`, `--primary` | 주 버튼 바탕 → `--accent-fill`(호버·눌림 `--accent-pressed`). 머리 영역·모바일 메뉴 바탕 → `--bg` + 아래 1 px `--separator`(띠가 꼭 필요하면 `--band` + `--on-band`). 글자 → `--text`. 별칭을 걸면 띠가 틸블루가 되거나 주 버튼이 검정이 되므로 걸지 않습니다 |
| `--primary-main`, `--accent-6`, `--secondary` | 글자·아이콘·선·초점 링 → `--accent`. 채움(주 버튼 하나, 켜진 토글, 진행 막대) → `--accent-fill` |
| `--primary-light` | 선택한 표 행, 파일을 끌어 올린 영역 → `--accent-tint`. 호버·배지·태그·사이드바 선택 → 바탕 없음 또는 `--bg-secondary` |
| `--accent-5`, `--accent-4`, `--accent-3` | 화면 UI에는 쓰지 않습니다. 그림·차트 계열 2·3·4단계로만 씁니다(기준 9장) |
| `--accent-1`, `--accent-2` | 대응 토큰이 없습니다. 옅은 바탕이 필요하면 `--accent-tint`(선택 행·끌어 올림만) 또는 `--bg-secondary`를 씁니다 |
| `--success`, `--warning`, `--info` | 대응 토큰이 없습니다. 성공은 ✓ + 글자, 주의는 '주의' 라벨(`--text` 600) + 이유 한 줄, 정보는 `--text` 글자입니다 |
| `--text-placeholder`, `--text-disabled` | `--text-tertiary` |
| `--border-default`, `--border-color` | 구분선·입력·카드 테두리 → `--separator`. 목록·표 행 사이 → `--hairline` |
| `--border-focus` | `--accent`(2 px 링, 2 px 띄움, 번짐 그림자 없음) |
| `--bg-page`, `--bg-input` | `--bg` |
| `--bg-card` | `--bg-secondary` 면, 또는 `--bg` + 1 px `--separator` 테두리 |

옛 색이 남았는지는 아래 명령으로 찾습니다. 결과가 토큰 블록 밖에서 나오면 고칩니다.

```bash
grep -inE "0c3026|0d3a2d|1a5040|cce3dd|b2d9d8|linear-gradient|radial-gradient|text-shadow|fonts.googleapis" 앱이름.html
```

### 3.2 토스트 알림 추가

기존 `alert()` 사용 코드를 토스트로 교체:

```javascript
// 기존 코드
alert('저장되었습니다.');

// 개선된 코드
showToast('저장되었습니다.', 'success');
```

알림은 화면 아래 가운데에 나오고 3초 뒤 사라집니다. 실패 알림은 사라지지 않고 원인과 할 일을 적습니다. 스타일은 `docs/COMPONENT_PATTERNS.md` 2장을 씁니다.

토스트 시스템 HTML:
```html
<div class="toast-container" id="toastContainer"></div>
```

토스트 함수:
```javascript
// 닫기 아이콘(COMPONENT_PATTERNS 0장의 선 아이콘)
const ICON_CLOSE = '<svg class="icon" viewBox="0 0 16 16" aria-hidden="true"><path d="M4 4l8 8M12 4l-8 8"/></svg>';

function showToast(message, type = 'info', duration = 3000) {
    const container = document.getElementById('toastContainer');
    const toast = document.createElement('div');
    toast.className = `toast toast-${type}`;
    toast.setAttribute('role', type === 'error' ? 'alert' : 'status');

    // 색 대신 기호·글자로 종류를 알립니다
    const label = { success: '✓', warning: '주의' }[type] || '';
    toast.innerHTML = `
        ${label ? `<span class="toast-label">${label}</span>` : ''}
        <span class="toast-message">${message}</span>
        <button class="toast-close" aria-label="닫기" onclick="this.parentElement.remove()">${ICON_CLOSE}</button>
    `;
    container.appendChild(toast);

    // 실패 알림은 저절로 닫지 않습니다
    if (type === 'error') return;
    setTimeout(() => toast.remove(), duration);
}
```

### 3.3 폼 요소 개선

표준 폼 클래스 적용:
```html
<div class="form-group">
    <label for="input1" class="form-label">
        레이블 <span class="required">*</span>
    </label>
    <input type="text" id="input1" class="form-input" placeholder="예: 값">
    <p class="form-hint">도움말</p>
    <p class="form-error">오류 메시지</p>
</div>
```

- 입력 상자는 `--bg` 바탕, 1 px `--separator`, 모서리 8 px, 높이 32 px입니다. 초점 때 2 px `--accent` 링을 둡니다.
- 필수 표시 `*`는 빨강을 쓰지 않고 `--text-secondary`로 둡니다.
- 오류 메시지는 입력 아래 `--danger` 글자로 적습니다. '무엇이 안 됐는지 + 어떻게 하면 되는지'를 씁니다(기준 7장).
- 자리표시는 `--text-tertiary`이고 기울이지 않습니다.

### 3.4 접근성 개선

필수 ARIA 속성:
```html
<!-- 탭 -->
<div class="tabs" role="tablist">
    <button class="tab" role="tab" aria-selected="true" aria-controls="panel1">탭 1</button>
</div>
<div id="panel1" role="tabpanel" aria-labelledby="tab1">내용</div>

<!-- 모달 -->
<div class="modal" role="dialog" aria-modal="true" aria-labelledby="modalTitle">
    <h2 id="modalTitle">제목</h2>
</div>

<!-- 알림 -->
<div role="alert" aria-live="polite">메시지</div>
```

---

## 4. 체크리스트

### 개선 시 확인 사항

- [ ] 색이 기준 2.1 토큰만 쓰는가? (토큰 블록 밖에 `#RRGGBB`, `rgb(`, `rgba(`, `hsl(`이 없는가)
- [ ] 틸블루로 채운 버튼이 한 화면에 하나인가? (켜진 토글·진행 막대 제외)
- [ ] 그라데이션, 글자 그림자, 색 띠, 이모지가 없는가?
- [ ] 호버·선택·눌림 상태에서도 글자가 읽히는가? (기준 2.3의 제약)
- [ ] 글꼴을 인터넷 없이 쓰는가? (Google Fonts·CDN 글꼴 링크가 없는가)
- [ ] 모든 입력 필드에 레이블이 있는가?
- [ ] 포커스 상태가 명확하게 표시되는가? (2 px `--accent` 링, 2 px 띄움)
- [ ] 터치 화면에서 누르는 영역이 44 px 이상인가? (보이는 높이는 버튼·입력 32 px, 누르는 영역만 넓힘)
- [ ] 모바일에서 정상 동작하는가?
- [ ] 토스트 알림을 사용하는가? (alert 대신, 실패 알림은 자동으로 닫지 않음)
- [ ] ARIA 속성이 적용되어 있는가?
- [ ] 로딩 상태가 표시되는가? (1초 넘는 작업은 4 px 진행 막대 + 'n장 중 k장')
- [ ] 빈 상태(Empty State)가 처리되어 있는가? (할 일 한 문장)
- [ ] 밝은 화면과 어두운 화면을 캡처해 기준과 비교했는가?

---

## 5. 참고 자료

- **디자인 기준(최우선)**: `plantimg/docs/DESIGN.md`
- **디자인 시스템**: `docs/DESIGN_SYSTEM.md`
- **컴포넌트 코드**: `docs/COMPONENT_PATTERNS.md`
- **표준 CSS 변수**: `shared/css-variables.css` (아직 옛 기준입니다. 토큰·글꼴을 바꾸기 전에는 복사하지 않습니다)
- **앱 템플릿**: `shared/app-template.html` (아직 옛 기준입니다. 토큰·글꼴을 바꾸기 전에는 복사하지 않습니다)

---

## 6. 변경 이력

| 날짜 | 버전 | 내용 |
|------|------|------|
| 2024-12-24 | 1.0 | 초기 문서 작성 |
| 2026-12-08 | 2.0 | 새 디자인 기준(`plantimg/docs/DESIGN.md`, 흑백 + 틸블루 하나)에 맞춰 개선 목표, 3장 작업 가이드, 4장 체크리스트, 5장 참고 자료를 바꿈. 1장 현황과 2장 현재 상태는 옛 기준 기록으로 둠 |
