# Factory & Supplier Email Management

해외 공장·협력업체 이메일을 분석하고, 회신 초안(A/B × 한·영)을 쓰고, 생산·구매·납기·품질 업무의 진행 상황을 추적하기 위한 지침과 템플릿 저장소입니다.

## 구성

| 경로 | 내용 |
|---|---|
| `docs/00_프로젝트_개요.md` | 프로젝트 지침 (통합본 v1). Claude가 따르는 작성·분석 규칙 |
| `templates/01_공장_프로필.md` | 공장별 정보, 담당자, 업무 특성, 주요 이력 템플릿 |
| `templates/02_협력업체_프로필.md` | 협력업체별 정보, 거래 조건, 단가 이력 템플릿 |
| `templates/03_작업_이력.md` | 건별 요청·약속·미결 사항 추적 템플릿 (핵심 문서) |
| `CLAUDE.md` | 이 저장소에서 작업하는 Claude 세션용 안내 |
| `tools/worklog.py` | 03_작업_이력.md 파서 (상태값 정규화 포함) |
| `tools/sync_excel.py` | 03의 요청 항목을 04 Excel의 Follow-up 시트로 옮기는 스크립트 |
| `tools/check_followups.py` | 예정일 경과·지연·미결·약속 미확정 항목 점검 스크립트 |

`04_업무별_관리현황.xlsx`(Excel 진행 현황표)는 실제 거래 데이터가 쌓이는 파일이라 저장소에 넣지 않았습니다.

## 사용 방법

1. 지침을 바꿀 때는 `docs/00_프로젝트_개요.md`를 고치고 PR로 변경 이력을 남깁니다.
2. 새 공장이나 협력업체가 생기면 `templates/`의 블록을 복사해 씁니다.
3. 실제 거래 내용(담당자 이메일, 단가, PO 등)은 공개 범위를 확인한 뒤에만 저장소에 올립니다.

## 스크립트

Python 3.10 이상과 `pip install -r requirements.txt`(openpyxl)가 필요합니다.

```
# 후속 조치 점검: 예정일 경과, Delayed, [약속 미확정], Pending, 상태값 오류, 예정일 없음
python tools/check_followups.py 03_작업_이력.md
python tools/check_followups.py 03_작업_이력.md --today 2026-12-22

# 03 → 04 Follow-up 시트 동기화 (기본: 04_업무별_관리현황_synced.xlsx를 새로 만듦)
python tools/sync_excel.py 03_작업_이력.md 04_업무별_관리현황.xlsx
python tools/sync_excel.py 03_작업_이력.md 04_업무별_관리현황.xlsx --in-place   # 원본 덮어쓰기
```

동기화 규칙은 다음과 같습니다.

- Follow-up 시트의 2행부터 값만 지우고 다시 씁니다. 서식, 드롭다운, 요약 시트 수식은 그대로입니다.
- 03 표는 열 이름으로 읽으므로 담당자·완료 여부 열이 없는 6열 표도 됩니다.
- `Pending (시정조치 요청)`은 `Pending`으로 쓰고 괄호 안 내용을 Notice에 남깁니다.
- `[약속 미확정]`은 `Pending`으로 쓰고 Notice에 태그를 남깁니다.
- 여섯 상태에 맞지 않는 값(예: `Requested 전`)은 상태 칸을 비우고 Notice에 `[확인 필요]`로 원문을 남깁니다.
- 03에 항목별 요청일이 없으므로 요청일 열은 비워 둡니다. 날짜를 지어내지 않습니다.

## 업무 상태 값

`Requested` / `Confirmed` / `In Progress` / `Completed` / `Pending` / `Delayed`

"We will check", "We will try" 같은 답변은 `Confirmed`가 아니라 `Pending` 또는 `[약속 미확정]`으로 기록합니다.
