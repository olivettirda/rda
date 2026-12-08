# 공통 컴포넌트 패턴

화면·문서·그림은 `plantimg/docs/DESIGN.md`(디자인 기준 — 애플식 흑백 + 틸블루 하나)를 따릅니다. 색은 토큰만 쓰고 강조색은 틸블루 `#017F97` 하나입니다.

복사하여 사용할 수 있는 표준 UI 컴포넌트 코드 스니펫 모음입니다.

- 아래 CSS는 기준 2.1의 토큰(`var(--bg)`, `var(--text)`, `var(--accent)` 등)만 씁니다. 색 값을 직접 적지 않습니다.
- 토큰 값(밝은 화면·어두운 화면)은 기준 2.1의 블록을 그대로 복사해 `<style>` 맨 위 `:root`에 둡니다.
- 간격 변수 `--space-1`(4 px)·`--space-2`(8)·`--space-3`(12)·`--space-4`(16)·`--space-6`(24)은 `docs/DESIGN_SYSTEM.md`의 이름을 씁니다.
- 글자 크기·굵기는 기준 3장 표의 값을 그대로 적었습니다.
- 움직임은 150~200 ms입니다. `prefers-reduced-motion`이면 끕니다(`docs/DESIGN_SYSTEM.md`의 접근성 블록).
- 기준에 값이 없어 판단한 곳은 맨 아래 '확인 필요'에 모았습니다.

---

## 0. 공통: 선 아이콘과 누르는 영역

이모지 대신 선 아이콘(1.5 px 선)을 씁니다. 아이콘은 HTML 안에 넣어 인터넷 없이 씁니다.

### HTML
```html
<!-- 닫기·지우기 -->
<svg class="icon" viewBox="0 0 16 16" aria-hidden="true"><path d="M4 4l8 8M12 4l-8 8"/></svg>

<!-- 검색 -->
<svg class="icon" viewBox="0 0 16 16" aria-hidden="true"><circle cx="7" cy="7" r="4.5"/><path d="M10.5 10.5L14 14"/></svg>

<!-- 파일 올리기 -->
<svg class="icon" viewBox="0 0 16 16" aria-hidden="true"><path d="M8 11V3M4.5 6.5L8 3l3.5 3.5M3 13h10"/></svg>
```

### CSS
```css
/* 선 아이콘: 색은 글자 색(currentColor)을 따릅니다 */
.icon {
    width: 16px;
    height: 16px;
    flex-shrink: 0;
    fill: none;
    stroke: currentColor;
    stroke-width: 1.5;
    stroke-linecap: round;
    stroke-linejoin: round;
}

/* 아이콘을 키워도 선은 1.5 px로 둡니다 */
.icon * {
    vector-effect: non-scaling-stroke;
}

/* 터치 화면: 보이는 크기는 그대로 두고 누르는 영역만 44 px로 넓힙니다 */
@media (pointer: coarse) {
    .toast-close,
    .modal-close {
        position: relative;
    }

    .toast-close::after,
    .modal-close::after,
    .search-clear::after {
        content: "";
        position: absolute;
        top: 50%;
        left: 50%;
        width: 44px;
        height: 44px;
        transform: translate(-50%, -50%);
    }
}
```

---

## 1. 탭 네비게이션

기준 6장의 구획 버튼·탭입니다. 회색 바탕 안에서 선택한 칸만 흰 칸과 굵은 글자(600)로 보입니다. 선택을 틸블루로 채우지 않습니다.

### HTML
```html
<div class="tabs" role="tablist">
    <button class="tab active" role="tab" aria-selected="true" data-tab="tab1">탭 1</button>
    <button class="tab" role="tab" aria-selected="false" data-tab="tab2">탭 2</button>
    <button class="tab" role="tab" aria-selected="false" data-tab="tab3">탭 3</button>
</div>

<div id="tab1" class="tab-content active" role="tabpanel">
    탭 1 내용
</div>
<div id="tab2" class="tab-content" role="tabpanel">
    탭 2 내용
</div>
<div id="tab3" class="tab-content" role="tabpanel">
    탭 3 내용
</div>
```

### CSS
```css
.tabs {
    display: inline-flex;
    gap: var(--space-1);
    padding: var(--space-1);
    margin-bottom: var(--space-6);
    background: var(--bg-tertiary);
    border-radius: 12px;
}

.tab {
    padding: var(--space-1) var(--space-4);
    color: var(--text);              /* 이 바탕 위 글자는 --text(--text-secondary는 4.2:1, 기준 2.3) */
    background: none;
    border: none;
    border-radius: 8px;
    cursor: pointer;
    transition: background-color 0.2s ease;
    font-family: inherit;
    font-size: 14px;
    line-height: 20px;
    font-weight: 500;
    word-break: keep-all;
}

.tab.active {
    background: var(--bg-raised);
    font-weight: 600;
}

.tab-content {
    display: none;
}

.tab-content.active {
    display: block;
    animation: fadeIn 0.2s ease;
}

@keyframes fadeIn {
    from { opacity: 0; }
    to { opacity: 1; }
}

/* 탭이 많아 구획 버튼에 다 들어가지 않을 때: 밑줄형(<div class="tabs tabs-underline">)
   선만 --accent, 글자는 --text 그대로 둡니다 */
.tabs.tabs-underline {
    display: flex;
    padding: 0;
    background: none;
    border-radius: 0;
    border-bottom: 1px solid var(--separator);
}

.tabs-underline .tab {
    padding: var(--space-2) var(--space-4);
    border-radius: 0;
    border-bottom: 2px solid transparent;
}

.tabs-underline .tab.active {
    background: none;
    border-bottom-color: var(--accent);
}
```

### JavaScript
```javascript
document.querySelectorAll('.tab').forEach(tab => {
    tab.addEventListener('click', function() {
        const tabId = this.dataset.tab;

        // 모든 탭 비활성화
        document.querySelectorAll('.tab').forEach(t => {
            t.classList.remove('active');
            t.setAttribute('aria-selected', 'false');
        });
        document.querySelectorAll('.tab-content').forEach(c => {
            c.classList.remove('active');
        });

        // 선택된 탭 활성화
        this.classList.add('active');
        this.setAttribute('aria-selected', 'true');
        document.getElementById(tabId).classList.add('active');
    });
});
```

---

## 2. 토스트 알림

기준 6장의 알림입니다. 화면 아래 가운데에 나오고 3초 뒤 사라집니다. 실패 알림은 사라지지 않고 원인과 할 일을 적습니다. 종류는 색 띠가 아니라 기호와 글자로 알립니다(성공 ✓, 주의 '주의' 라벨, 오류는 빨간 문구).

### HTML
```html
<div class="toast-container" id="toastContainer"></div>
```

### CSS
```css
.toast-container {
    position: fixed;
    bottom: var(--space-6);
    left: 50%;
    transform: translateX(-50%);
    z-index: 9999;
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: var(--space-2);
}

.toast {
    display: flex;
    align-items: flex-start;
    gap: var(--space-3);
    min-width: 300px;
    max-width: 450px;
    padding: var(--space-3) var(--space-4);
    color: var(--text);
    background: var(--bg);
    border: 1px solid var(--separator);   /* 어두운 화면에서도 바탕과 나뉘게 */
    border-radius: 8px;
    box-shadow: var(--shadow-float);
    font-size: 14px;
    line-height: 22px;
    word-break: keep-all;
    animation: toastIn 0.2s ease;
}

.toast.is-leaving {
    opacity: 0;
    transition: opacity 0.2s ease;
}

@keyframes toastIn {
    from { opacity: 0; }
    to { opacity: 1; }
}

/* 성공 ✓, 주의 '주의' 라벨 */
.toast-label {
    flex-shrink: 0;
    font-weight: 600;
}

/* 오류 문구만 빨강입니다. 알림 바탕이 --bg라 대비 4.5:1(어두운 화면 5.8:1, 기준 2.3) */
.toast-error .toast-message {
    color: var(--danger);
}

.toast-close {
    display: flex;
    align-items: center;
    justify-content: center;
    width: 24px;
    height: 24px;
    margin-left: auto;
    padding: 0;
    color: var(--text-secondary);
    background: none;
    border: none;
    border-radius: 8px;
    cursor: pointer;
    transition: color 0.2s ease;
}

.toast-close:hover {
    color: var(--text);
}
```

### JavaScript
```javascript
// 닫기 아이콘(0장의 선 아이콘)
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

    // 실패 알림은 저절로 닫지 않습니다. 원인과 할 일을 읽고 직접 닫습니다
    if (type === 'error') return;

    setTimeout(() => {
        toast.classList.add('is-leaving');
        setTimeout(() => toast.remove(), 200);
    }, duration);
}

// 사용 예시
showToast('저장되었습니다.', 'success');
showToast('파일을 읽지 못했습니다. 엑셀(.xlsx) 파일인지 확인해 주세요.', 'error');
showToast('빈 칸이 3개 있습니다. 결과표에는 빈 값으로 나갑니다.', 'warning');
showToast('결과는 결과 폴더에 저장됩니다.', 'info');
```

---

## 3. 모달

기준 6장의 대화상자입니다. 떠 있는 것이므로 `--shadow-float`를 씁니다. 안의 주 버튼은 하나입니다. 되돌릴 수 없는 동작을 확인하는 대화상자에서만 동사 버튼을 `--danger`로 채웁니다.

### HTML
```html
<div class="modal-overlay" id="myModal">
    <div class="modal" role="dialog" aria-modal="true" aria-labelledby="modalTitle">
        <div class="modal-header">
            <h3 class="modal-title" id="modalTitle">모달 제목</h3>
            <button class="modal-close" aria-label="닫기" onclick="closeModal('myModal')">
                <svg class="icon" viewBox="0 0 16 16" aria-hidden="true"><path d="M4 4l8 8M12 4l-8 8"/></svg>
            </button>
        </div>
        <div class="modal-body">
            <p>모달 내용이 여기에 표시됩니다.</p>
        </div>
        <div class="modal-footer">
            <button class="btn btn-secondary" onclick="closeModal('myModal')">취소</button>
            <button class="btn btn-primary">확인</button>
        </div>
    </div>
</div>
```

### CSS
```css
.modal-overlay {
    position: fixed;
    inset: 0;
    /* 막(scrim) 색은 기준 2.1에 토큰이 없습니다(확인 필요).
       정하면 토큰 파일에 이름(가칭 --scrim)을 붙여 넣습니다. 정하기 전에는 막이 투명합니다. */
    background: var(--scrim, transparent);
    display: flex;
    align-items: center;
    justify-content: center;
    z-index: 10000;
    opacity: 0;
    visibility: hidden;
    transition: opacity 0.2s ease, visibility 0.2s ease;
}

.modal-overlay.open {
    opacity: 1;
    visibility: visible;
}

.modal {
    width: 90%;
    max-width: 500px;
    max-height: 90vh;
    overflow: hidden;
    color: var(--text);
    background: var(--bg);
    border: 1px solid var(--separator);   /* 어두운 화면에서도 바탕과 나뉘게 */
    border-radius: 14px;
    box-shadow: var(--shadow-float);
}

.modal-header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 16px 24px;
    border-bottom: 1px solid var(--separator);
}

.modal-title {
    margin: 0;
    font-size: 16px;
    line-height: 24px;
    font-weight: 600;
}

.modal-close {
    width: 32px;
    height: 32px;
    display: flex;
    align-items: center;
    justify-content: center;
    padding: 0;
    color: var(--text-secondary);
    background: none;
    border: none;
    border-radius: 8px;
    cursor: pointer;
    transition: background-color 0.2s ease;
}

.modal-close:hover {
    background: var(--bg-secondary);
}

.modal-body {
    padding: 24px;
    overflow-y: auto;
    max-height: 60vh;
    font-size: 14px;
    line-height: 22px;
}

/* 아래쪽은 바탕 없이 위 1 px 선으로만 나눕니다 */
.modal-footer {
    display: flex;
    justify-content: flex-end;
    gap: 12px;
    padding: 16px 24px;
    border-top: 1px solid var(--separator);
}
```

### JavaScript
```javascript
function openModal(modalId) {
    document.getElementById(modalId).classList.add('open');
    document.body.style.overflow = 'hidden';
}

function closeModal(modalId) {
    document.getElementById(modalId).classList.remove('open');
    document.body.style.overflow = '';
}

// ESC 키로 닫기
document.addEventListener('keydown', function(e) {
    if (e.key === 'Escape') {
        document.querySelectorAll('.modal-overlay.open').forEach(modal => {
            modal.classList.remove('open');
        });
        document.body.style.overflow = '';
    }
});

// 오버레이 클릭으로 닫기
document.querySelectorAll('.modal-overlay').forEach(overlay => {
    overlay.addEventListener('click', function(e) {
        if (e.target === this) {
            this.classList.remove('open');
            document.body.style.overflow = '';
        }
    });
});
```

---

## 4. 파일 업로드 (드래그앤드롭)

기준 6장의 끌어다 놓기 영역입니다. 파일을 끌어 올렸을 때만 테두리와 바탕이 바뀝니다. 호버에는 바꾸지 않습니다.

### HTML
```html
<div class="file-upload" id="dropZone">
    <div class="file-upload-icon">
        <svg class="icon" viewBox="0 0 16 16" aria-hidden="true"><path d="M8 11V3M4.5 6.5L8 3l3.5 3.5M3 13h10"/></svg>
    </div>
    <p class="file-upload-text">파일을 드래그하거나 클릭하여 업로드</p>
    <p class="file-upload-hint">최대 10MB, JPG/PNG/XLSX 지원</p>
    <input type="file" id="fileInput" hidden accept=".jpg,.png,.xlsx">
</div>
```

### CSS
```css
.file-upload {
    padding: 48px 24px;
    text-align: center;
    color: var(--text);
    background: var(--bg);
    border: 2px dashed var(--separator);
    border-radius: 12px;
    cursor: pointer;
    transition: border-color 0.2s ease, background-color 0.2s ease;
}

/* 파일을 끌어 올렸을 때만: 테두리 --accent, 바탕 --accent-tint(단색) */
.file-upload.drag-over {
    border-color: var(--accent);
    background: var(--accent-tint);
}

/* 옅은 틸블루 위 보조 글자는 4.47:1이라 글자를 --text로 둡니다 */
.file-upload.drag-over .file-upload-hint {
    color: var(--text);
}

.file-upload-icon {
    display: flex;
    justify-content: center;
    margin-bottom: var(--space-4);
    color: var(--text-secondary);
}

.file-upload-icon .icon {
    width: 24px;
    height: 24px;
}

.file-upload-text {
    font-size: 14px;
    line-height: 22px;
    color: var(--text);
    margin-bottom: var(--space-2);
}

.file-upload-hint {
    font-size: 13px;
    line-height: 20px;
    color: var(--text-secondary);
}
```

### JavaScript
```javascript
const dropZone = document.getElementById('dropZone');
const fileInput = document.getElementById('fileInput');

dropZone.addEventListener('click', () => fileInput.click());

dropZone.addEventListener('dragover', (e) => {
    e.preventDefault();
    dropZone.classList.add('drag-over');
});

dropZone.addEventListener('dragleave', () => {
    dropZone.classList.remove('drag-over');
});

dropZone.addEventListener('drop', (e) => {
    e.preventDefault();
    dropZone.classList.remove('drag-over');
    const files = e.dataTransfer.files;
    handleFiles(files);
});

fileInput.addEventListener('change', (e) => {
    handleFiles(e.target.files);
});

function handleFiles(files) {
    if (files.length === 0) return;
    const file = files[0];
    console.log('업로드된 파일:', file.name);
    // 파일 처리 로직
}
```

---

## 5. 테이블 (정렬 가능)

기준 6장의 표입니다. 머리글은 12 px 회색 글자로 위에 고정합니다. 행 사이는 1 px `--hairline`입니다. 숫자는 오른쪽 정렬하고 단위는 머리글에 적습니다.

### HTML
```html
<div class="table-wrapper">
    <table class="table" id="dataTable">
        <thead>
            <tr>
                <th class="sortable" data-sort="name">이름 ↕</th>
                <th class="sortable" data-sort="value">값 ↕</th>
                <th>상태</th>
                <th>액션</th>
            </tr>
        </thead>
        <tbody>
            <tr>
                <td>항목 1</td>
                <td class="numeric">1,234</td>
                <td>✓ 완료</td>
                <td class="actions">
                    <button class="btn btn-sm btn-secondary">수정</button>
                </td>
            </tr>
        </tbody>
    </table>
</div>
```

### CSS
```css
.table-wrapper {
    overflow-x: auto;
    border: 1px solid var(--separator);
    border-radius: 12px;
}

.table {
    width: 100%;
    border-collapse: collapse;
    color: var(--text);
    font-size: 14px;
    line-height: 22px;
    word-break: keep-all;
}

.table th,
.table td {
    padding: 12px 16px;
    text-align: left;
    border-bottom: 1px solid var(--hairline);
}

/* 머리글: 바탕 없음(페이지와 같은 --bg), 한 줄, 위에 고정 */
.table th {
    position: sticky;
    top: 0;
    background: var(--bg);
    color: var(--text-secondary);
    font-size: 12px;
    line-height: 16px;
    font-weight: 500;
    letter-spacing: 0.06em;
    white-space: nowrap;
}

.table th.sortable {
    cursor: pointer;
    user-select: none;
}

/* 호버는 글자 색만 바꿉니다 */
.table th.sortable:hover {
    color: var(--text);
}

/* 선택한 행: 글자는 --text 그대로(14.6:1). 이 위에 틸블루 작은 글자를 두지 않습니다(4.0:1, 기준 2.3) */
.table tbody tr.is-selected {
    background: var(--accent-tint);
}

.table tbody tr:last-child td {
    border-bottom: none;
}

.table td.numeric {
    text-align: right;
    font-variant-numeric: tabular-nums;
}

.table td.actions {
    text-align: right;
    white-space: nowrap;
}
```

- 상태는 색 배지 대신 기호와 글자로 적습니다(성공 ✓, 진행 ● `--accent`, 유지 ◐, 끝남 ○).
- 줄무늬가 필요하면 짝수 행에 `--bg-secondary`를 씁니다. 그 위에는 틸블루·빨강 작은 글자를 두지 않습니다(4.2:1, 4.1:1, 기준 2.3).

---

## 6. 로딩 상태

화면 전체를 덮는 로딩 막은 두지 않습니다(막 색 토큰이 기준에 없음). 기다리는 자리에 진행 막대나 스피너를 둡니다.

### 진행 막대 (1초 넘는 작업)
```html
<div class="progress" role="progressbar" aria-label="분석 진행" aria-valuemin="0" aria-valuemax="12" aria-valuenow="3">
    <div class="progress-fill" style="width: 25%"></div>
</div>
<p class="progress-text">12장 중 3장</p>
```

```css
/* 1초 넘는 작업: 4 px 막대 + 'n장 중 k장'(기준 6장) */
.progress {
    height: 4px;
    overflow: hidden;
    background: var(--bg-tertiary);
}

.progress-fill {
    height: 100%;
    background: var(--accent-fill);
    transition: width 0.2s ease;
}

.progress-text {
    margin-top: var(--space-2);
    font-size: 13px;
    line-height: 20px;
    color: var(--text-secondary);
    font-variant-numeric: tabular-nums;
}
```

- 채움과 홈의 대비는 밝은 화면 3.7:1, 어두운 화면 2.4:1입니다(직접 계산).
- 어두운 화면에서는 3:1에 못 미치므로 'n장 중 k장' 글자를 꼭 함께 둡니다.

### 스피너 (몇 단계인지 셀 수 없는 짧은 기다림)
```html
<div class="loading" role="status">
    <div class="spinner" aria-hidden="true"></div>
    <p>처리 중...</p>
</div>
```

```css
.spinner {
    width: 40px;
    height: 40px;
    border: 3px solid var(--separator);
    border-top-color: var(--accent);
    border-radius: 50%;
    animation: spin 1s linear infinite;
}

@keyframes spin {
    to { transform: rotate(360deg); }
}

.loading {
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    gap: 16px;
    color: var(--text-secondary);
    font-size: 13px;
    line-height: 20px;
}
```

### 스켈레톤 로딩
```html
<div class="skeleton-card">
    <div class="skeleton skeleton-avatar"></div>
    <div class="skeleton skeleton-text"></div>
    <div class="skeleton skeleton-text" style="width: 60%"></div>
</div>
```

```css
/* 단색 회색 면입니다. 그라데이션과 반짝이는 움직임을 쓰지 않습니다 */
.skeleton {
    background: var(--bg-secondary);
    border-radius: 4px;
}

.skeleton-text {
    height: 16px;
    margin-bottom: 8px;
}

.skeleton-avatar {
    width: 48px;
    height: 48px;
    border-radius: 50%;
}
```

---

## 7. Empty State

기준 5·6장의 빈 상태입니다. 할 일을 한 문장으로 가운데에 씁니다. 이모지와 큰 아이콘을 넣지 않습니다.

```html
<div class="empty-state">
    <p class="empty-state-text">데이터 추가를 눌러 첫 데이터를 넣어 주세요.</p>
    <button class="btn btn-primary">데이터 추가</button>
</div>
```

```css
.empty-state {
    text-align: center;
    padding: 48px 24px;
}

.empty-state-text {
    max-width: 400px;
    margin: 0 auto var(--space-4);
    font-size: 14px;
    line-height: 22px;
    color: var(--text-secondary);
    word-break: keep-all;
}
```

---

## 8. XLSX 파일 다운로드 (공통 패턴)

```javascript
// XLSX 라이브러리 필요
// <script src="https://cdnjs.cloudflare.com/ajax/libs/xlsx/0.18.5/xlsx.full.min.js"></script>

function downloadExcel(data, filename = 'data.xlsx', sheetName = 'Sheet1') {
    const worksheet = XLSX.utils.json_to_sheet(data);
    const workbook = XLSX.utils.book_new();
    XLSX.utils.book_append_sheet(workbook, worksheet, sheetName);
    XLSX.writeFile(workbook, filename);
    showToast('파일이 다운로드되었습니다.', 'success');
}

// 사용 예시
const data = [
    { 이름: '홍길동', 값: 100, 상태: '완료' },
    { 이름: '김철수', 값: 200, 상태: '진행중' }
];
downloadExcel(data, '결과.xlsx', '분석결과');
```

---

## 9. 폼 유효성 검사

```javascript
function validateForm(formId) {
    const form = document.getElementById(formId);
    const inputs = form.querySelectorAll('.form-input[required]');
    let isValid = true;

    inputs.forEach(input => {
        if (!input.value.trim()) {
            input.classList.add('is-invalid');
            isValid = false;
        } else {
            input.classList.remove('is-invalid');
        }
    });

    if (!isValid) {
        showToast('필수 항목을 입력해주세요.', 'error');
    }

    return isValid;
}

// 실시간 유효성 검사
document.querySelectorAll('.form-input[required]').forEach(input => {
    input.addEventListener('blur', function() {
        if (!this.value.trim()) {
            this.classList.add('is-invalid');
        } else {
            this.classList.remove('is-invalid');
        }
    });

    input.addEventListener('input', function() {
        if (this.classList.contains('is-invalid') && this.value.trim()) {
            this.classList.remove('is-invalid');
        }
    });
});
```

---

## 10. 검색 필터

```html
<div class="search-wrapper">
    <span class="search-icon" aria-hidden="true">
        <svg class="icon" viewBox="0 0 16 16"><circle cx="7" cy="7" r="4.5"/><path d="M10.5 10.5L14 14"/></svg>
    </span>
    <input type="text" class="form-input search-input" id="searchInput" placeholder="검색..." aria-label="검색">
    <button class="search-clear" id="searchClear" aria-label="검색어 지우기">
        <svg class="icon" viewBox="0 0 16 16" aria-hidden="true"><path d="M4 4l8 8M12 4l-8 8"/></svg>
    </button>
</div>
```

```css
.search-wrapper {
    position: relative;
}

.search-input {
    padding-left: 40px;
    padding-right: 40px;
}

.search-icon {
    position: absolute;
    left: 12px;
    top: 50%;
    transform: translateY(-50%);
    display: flex;
    color: var(--text-secondary);
    pointer-events: none;
}

.search-clear {
    position: absolute;
    right: 8px;
    top: 50%;
    transform: translateY(-50%);
    width: 24px;
    height: 24px;
    padding: 0;
    align-items: center;
    justify-content: center;
    color: var(--text-secondary);
    background: none;
    border: none;
    border-radius: 8px;
    cursor: pointer;
    transition: color 0.2s ease;
    display: none;
}

.search-clear:hover {
    color: var(--text);
}

.search-input:not(:placeholder-shown) ~ .search-clear {
    display: flex;
}
```

```javascript
const searchInput = document.getElementById('searchInput');
const searchClear = document.getElementById('searchClear');

searchInput.addEventListener('input', function() {
    const query = this.value.toLowerCase();
    filterData(query);
});

searchClear.addEventListener('click', function() {
    searchInput.value = '';
    filterData('');
    searchInput.focus();
});

function filterData(query) {
    // 데이터 필터링 로직
    const items = document.querySelectorAll('.data-item');
    items.forEach(item => {
        const text = item.textContent.toLowerCase();
        item.style.display = text.includes(query) ? '' : 'none';
    });
}
```

---

## 확인 필요(기준에 값이 없어 판단한 것)

| 자리 | 지금 둔 값 | 까닭 |
|---|---|---|
| 대화상자 뒤 막 색 | `var(--scrim, transparent)`(투명) | 기준 2.1에 막 토큰이 없습니다. 값을 새로 짓지 않았습니다 |
| 터치 화면 누르는 영역 | 아이콘 버튼만 44 px(보이는 크기는 그대로) | 기준 6장은 보이는 높이 32 px만 정합니다. WCAG 2.2 2.5.8(AA) 최소는 24 px입니다 |
| 밑줄형 탭 | 선 2 px `--accent`, 글자 `--text` | 기준 6장은 구획 버튼만 정합니다. 2.2는 활성 탭 표시를 틸블루 자리로 적습니다 |
| 진행 막대 홈 | `--bg-tertiary` | 홈 색은 기준에 없습니다. 회색 단계에서 골랐습니다 |
| 알림·대화상자 테두리 | 1 px `--separator` | 어두운 화면에서 `--bg`끼리 겹쳐 구분이 안 되므로 넣었습니다 |
| 알림 모서리 | 8 px | 알림 모서리는 기준에 없어 기존 값을 두었습니다 |
| 닫기 버튼 호버 | `--bg-secondary` | 보조 버튼 바탕과 같은 토큰입니다 |
| 표 행 호버 | 두지 않음 | 행 안의 보조 버튼(`--bg-secondary`)이 묻히고, 틸블루 글자가 4.2:1로 떨어집니다 |
| 스켈레톤 모서리 | 4 px | 기준 4장 목록에 없는 요소라 기존 값을 두었습니다 |
