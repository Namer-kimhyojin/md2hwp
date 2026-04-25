# md2hwp 넘버링 규칙 (no-rules.md)

> 이 문서는 프로그램이 실제로 동작하는 방식을 기술합니다.
> 잘못된 항목을 수정하면 엔진에 반영할 수 있습니다.

---

## 1. 넘버링 모드 (전역)

설정 위치: `numbering.mode`

| 모드 | 동작 |
|------|------|
| `preserve` | 마크다운 원본 번호를 그대로 유지. 번호가 없으면 번호 없이 출력 |
| `auto` | 기존 번호를 제거하고 레벨 설정의 format으로 새 번호 부여 |
| `outline` | 기존 번호를 제거하고 HWP 개요 스타일(개요 1~6) 적용 |

---

## 2. 마크다운 요소와 위계 매핑

```
# 제목      → heading level 1  (H1)
## 제목     → heading level 2  (H2)
### 제목    → heading level 3  (H3)
#### 제목   → heading level 4  (H4)
##### 제목  → heading level 5  (H5)
###### 제목 → heading level 6  (H6)

1. 항목     → OL (ordered list), depth 1
   1. 항목  → OL depth 2
- 항목      → UL (unordered list), depth 1
   - 항목   → UL depth 2
```

- **Heading과 List는 별개의 위계**입니다.
- List depth는 heading 아래에서 시작합니다. heading3 아래 첫 번째 list는 depth 1.
- 들여쓰기 공백 계산: `indent_level = heading_level + list_depth`

---

## 3. 레벨 설정 (numbering.levels)

레벨 1~10까지 개별 설정. 각 레벨은 다음을 가집니다:

| 필드 | 의미 |
|------|------|
| `format` | 번호 형식 (아래 표 참고) |
| `bullet_symbol` | UL일 때 사용할 기호 |
| `list_type` | `auto` / `ol` / `ul` — 소스 무관하게 OL·UL 강제 여부 |
| `use_as_body` | True이면 이 레벨부터 heading이 아닌 본문 위계로 처리 |
| `space_before_mm` | 단락 앞 간격 (mm) |
| `space_after_mm` | 단락 뒤 간격 (mm) |
| `per_level_spaces` | 들여쓰기 공백 칸 수 (해당 레벨 1칸 기준) |
| `apply_hanging_indent` | 내어쓰기 적용 여부 |
| `per_level_mm` | 내어쓰기 레벨 간격 (mm) |
| `content_gap_mm` | 번호와 본문 텍스트 사이 간격 (mm) |

### 번호 형식 (format)

| format 값 | 출력 예 |
|-----------|--------|
| `decimal_dot` | 1. 2. 3. |
| `korean_ga_dot` | 가. 나. 다. |
| `decimal_paren` | 1) 2) 3) |
| `korean_ga_paren` | 가) 나) 다) |
| `paren_decimal` | (1) (2) (3) |
| `paren_korean_ga` | (가) (나) (다) |
| `circled_decimal` | ① ② ③ |
| `lower_alpha` | a. b. c. |
| `upper_alpha` | A. B. C. |
| `lower_roman` | i. ii. iii. |
| `upper_roman` | I. II. III. |
| `bullet_hyphen` | - |
| `bullet_dot` | · |
| `bullet_arrow` | → |

---

## 4. Heading 처리 규칙

### 4-1. `preserve` 모드
- 원본 텍스트를 그대로 사용합니다.
- `### 가. 운영 개요` → `가. 운영 개요` (그대로)

### 4-2. `auto` 모드
- 원본의 번호·기호 prefix를 제거합니다 (`_strip_hierarchy_like_prefix`).
- 해당 level의 `format`으로 새 번호를 부여합니다.
- 카운터는 level별로 독립 관리. 상위 heading이 나타나면 하위 카운터 리셋.
- `use_business_symbols: true`이면 숫자 대신 행정 기호 사용 (아래 참고).

예시 (official 프리셋, auto 모드):
```
# 캠퍼스 관리                → 1. 캠퍼스 관리        (level1, decimal_dot)
## 도심 캠퍼스타운           → 가. 도심 캠퍼스타운   (level2, korean_ga_dot)
### 가. 운영 개요            → 1) 운영 개요          (level3, decimal_paren)
### 나. 시설 운영            → 2) 시설 운영          (level3, decimal_paren)
## 온라인 캠퍼스             → 나. 온라인 캠퍼스     (level2, korean_ga_dot)
### 개요                     → 1) 개요              (level3 카운터 리셋)
```

### 4-3. `outline` 모드
- 원본 번호를 제거하고, HWP 개요 스타일(개요 1, 개요 2, ...) 적용.
- 번호 표시는 HWP 자체 개요 스타일이 담당합니다.

### 4-4. `use_as_body: true` 레벨
- 해당 레벨 이상의 heading은 heading 스타일이 아닌 body 스타일로 처리됩니다.
- 들여쓰기 공백이 붙고, 번호 형식은 해당 레벨 설정을 따릅니다.
- `body_level_start`: levels 중 가장 상위 `use_as_body=true` 레벨이 자동 결정.

---

## 5. List 처리 규칙

### 5-1. list_type (OL/UL 강제)

| list_type | 동작 |
|-----------|------|
| `auto` | 소스 그대로 — OL이면 OL, UL이면 UL |
| `ol` | UL 소스여도 OL(번호 목록)로 강제 |
| `ul` | OL 소스여도 UL(기호 목록)로 강제 |

### 5-2. OL (순서 목록) 처리

- **`auto` 모드**: 해당 레벨 `format`으로 번호 부여. 소스 번호 무시.
- **`preserve`/기타 모드**: 소스 마크다운의 번호·마커(`1.`, `1)`)를 그대로 사용.
- 단, 항목 텍스트 자체에 번호 prefix가 있으면 (`_has_number_like_prefix`) → 소스 번호를 그대로 두고 레벨 번호 미부여.

### 5-3. UL (비순서 목록) 처리

`auto` 모드에서 항목 텍스트 앞의 행정 기호를 감지합니다:

| 감지 기호 | 위계 rank |
|-----------|----------|
| `□` | 1 |
| `○`, `ㅇ` | 2 |
| `-` | 3 |
| `·`, `•` | 4 |
| `※` | 5 |

- 기호가 감지되면: 기호를 제거하고, rank 기반으로 effective_depth 재계산 → 해당 depth 스타일 적용.
- 텍스트에 bullet 기호(`-`, `*`, `•` 등)가 이미 있으면 그대로 유지 (prefix로 처리).
- 위 두 경우 모두 아니면: 해당 depth의 `bullet_symbol`을 prefix로 부여.

### 5-4. 들여쓰기

- `indent_level = heading_level + list_depth`
- 각 레벨의 `per_level_spaces` 칸 수를 누적하여 공백 생성.
- `apply_hanging_indent: true`이면 prefix 너비만큼 내어쓰기(first_line_indent 음수) 적용.

---

## 6. 행정 기호 모드 (use_business_symbols)

`numbering.use_business_symbols: true`이면 heading과 UL에 행정 기호를 사용합니다.

### Heading 기호
| level | 기호 |
|-------|------|
| 1 | (없음, 텍스트만) |
| 2 | □ |
| 3 | ㅇ |
| 4 | - |
| 5 | · |
| 6 | ※ |

### UL 기호
| depth | 기호 |
|-------|------|
| 1 | ㅇ |
| 2 | - |
| 3 | · |
| 4+ | ※ |

---

## 7. Body 스타일 선택 (list depth 기준)

| list depth | 적용 스타일 |
|-----------|------------|
| 1 | `body` |
| 2 | `body2` |
| 3 | `body3` |
| 4+ | `body4` |

---

## 8. 현재 official 프리셋 기본값

```
level 1: format=decimal_dot,      list_type=ol,   use_as_body=false
level 2: format=korean_ga_dot,    list_type=auto, use_as_body=false
level 3: format=decimal_paren,    list_type=ol,   use_as_body=false
level 4: format=korean_ga_paren,  list_type=auto, use_as_body=false
level 5: format=paren_decimal,    list_type=ol,   use_as_body=false
level 6: format=paren_korean_ga,  list_type=auto, use_as_body=false
level 7: format=circled_decimal,  list_type=auto, use_as_body=true
level 8: format=decimal_dot,      list_type=auto, use_as_body=true
level 9: format=decimal_dot,      list_type=auto, use_as_body=true
level 10: format=decimal_dot,     list_type=auto, use_as_body=true
```

---

## 9. 설정 역할 분리 원칙

| 설정 위치 | 담당 항목 |
|-----------|-----------|
| **위계 스타일 탭** | 폰트명, 크기, 색상, 굵기, 기울임, 줄간격, 정렬, 배경색 |
| **넘버링 탭 > 레벨별** | 들여쓰기(칸) → heading/list 위계 공통 적용, 내어쓰기, 단락 앞/뒤 간격, 번호 형식 |

- 위계 스타일 탭에서 `왼쪽 들여쓰기(mm)`, `첫 줄 들여쓰기(mm)` 항목은 **표시되지 않습니다**.
- Heading 들여쓰기는 엔진이 `per_level_spaces × 3mm`로 자동 계산하여 `left_indent`에 적용합니다 (H1=0, H2=3mm, H3=6mm ...).
- List 들여쓰기는 `indent_level = heading_level + list_depth`에 해당하는 `per_level_spaces` 누적 공백으로 처리됩니다.

## 10. 알려진 현재 동작 이슈

- **카운터는 문서 전체 공유**: 여러 H1이 있을 때 H2 카운터가 H1 변경 시 리셋됩니다. H3 이하도 동일하게 상위 heading 등장 시 리셋.
