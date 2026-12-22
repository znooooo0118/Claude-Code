"""03_작업_이력.md의 요청 항목을 04_업무별_관리현황.xlsx의 Follow-up 시트로 옮긴다.

사용법:
    python tools/sync_excel.py 03_작업_이력.md 04_업무별_관리현황.xlsx
    python tools/sync_excel.py 03_작업_이력.md 04_업무별_관리현황.xlsx -o 결과.xlsx
    python tools/sync_excel.py 03_작업_이력.md 04_업무별_관리현황.xlsx --in-place

- 기본으로는 원본 옆에 `<원본>_synced.xlsx`를 새로 만들고, 원본은 건드리지 않는다.
- Follow-up 시트의 2행부터 값만 지우고 다시 쓴다. 서식, 드롭다운, 다른 시트와 요약 수식은 그대로 둔다.
- 03에 없는 날짜는 채우지 않는다. 상태를 정규화하며 덜어 낸 내용은 Notice 열에 남긴다.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import openpyxl

sys.path.insert(0, str(Path(__file__).resolve().parent))
from worklog import WorkItem, load_worklog  # noqa: E402

SHEET = "Follow-up"
COLUMNS = (
    "#",
    "상대명",
    "관리 영역",
    "요청 내용",
    "요청일",
    "상대방 답변 (요지)",
    "상태",
    "담당자",
    "완료 예정일",
    "완료 여부",
    "Notice",
)


def item_notice(item: WorkItem) -> str:
    notes = [f"건: {item.case.name or item.case.title}"]
    if item.status is None:
        if item.status_raw:
            notes.append(f"[확인 필요] 상태값 '{item.status_raw}'은 여섯 상태에 없음")
        else:
            notes.append("[확인 필요] 상태 비어 있음")
    elif item.status_note:
        notes.append(item.status_note if item.status_note.startswith("[") else f"상태 메모: {item.status_note}")
    if item.due_raw and item.due is None:
        notes.append(f"완료 예정일 원문: {item.due_raw}")
    return " / ".join(notes)


def item_row(item: WorkItem) -> list:
    case = item.case
    if item.done:
        done = item.done
    elif item.status == "Completed":
        done = "Y"
    else:
        done = None
    return [
        int(item.no) if item.no.isdigit() else (item.no or None),
        item.target or case.party or None,
        case.areas[0] if case.areas else None,
        item.request,
        None,  # 요청일: 03에는 항목별 요청일이 없으므로 비워 둔다
        item.reply or None,
        item.status,
        item.owner or None,
        item.due,
        done,
        item_notice(item),
    ]


def sync(items: list[WorkItem], workbook_path: Path, output_path: Path) -> int:
    wb = openpyxl.load_workbook(workbook_path)
    if SHEET not in wb.sheetnames:
        raise SystemExit(f"'{SHEET}' 시트가 없습니다: {workbook_path}")
    ws = wb[SHEET]

    header = tuple(c.value for c in ws[1][: len(COLUMNS)])
    if header != COLUMNS:
        raise SystemExit(f"'{SHEET}' 시트의 머리글이 예상과 다릅니다.\n예상: {COLUMNS}\n실제: {header}")

    for row in ws.iter_rows(min_row=2, max_col=len(COLUMNS)):
        for cell in row:
            cell.value = None

    for r, item in enumerate(items, start=2):
        for c, value in enumerate(item_row(item), start=1):
            cell = ws.cell(row=r, column=c, value=value)
            if c == COLUMNS.index("완료 예정일") + 1 and value is not None:
                cell.number_format = "yyyy-mm-dd"

    wb.save(output_path)
    return len(items)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("worklog", type=Path, help="03_작업_이력.md 경로")
    parser.add_argument("workbook", type=Path, help="04_업무별_관리현황.xlsx 경로")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("-o", "--output", type=Path, help="결과 파일 경로")
    group.add_argument("--in-place", action="store_true", help="원본 xlsx를 덮어쓴다")
    args = parser.parse_args(argv)

    if args.in_place:
        output = args.workbook
    else:
        output = args.output or args.workbook.with_name(f"{args.workbook.stem}_synced.xlsx")

    items = load_worklog(args.worklog)
    count = sync(items, args.workbook, output)
    unknown = sum(1 for i in items if i.status is None)
    print(f"{count}개 항목을 '{SHEET}' 시트에 썼습니다: {output}")
    if unknown:
        print(f"상태를 판단하지 못한 항목 {unknown}개는 상태 칸을 비우고 Notice에 원문을 남겼습니다.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
