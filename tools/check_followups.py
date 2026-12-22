"""03_작업_이력.md에서 후속 조치가 필요한 항목을 뽑아 한국어 요약으로 보여 준다.

사용법:
    python tools/check_followups.py 03_작업_이력.md
    python tools/check_followups.py 03_작업_이력.md --today 2026-12-22

뽑는 항목 (Completed는 제외):
1/ 완료 예정일이 지난 항목
2/ Delayed 항목
3/ 상대가 확정하지 않은 약속 ([약속 미확정])
4/ Pending 항목
5/ 상태값이 여섯 가지에 맞지 않는 항목
6/ 완료 예정일이 비어 있는 항목
그리고 각 건의 Notice 중 [확인 필요]·[주의]·[지연]·[미결 사항]·[재확인 필요]를 함께 보여 준다.
"""

from __future__ import annotations

import argparse
import datetime as dt
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from worklog import WorkItem, load_worklog  # noqa: E402


def classify(items: list[WorkItem], today: dt.date) -> dict[str, list[WorkItem]]:
    groups: dict[str, list[WorkItem]] = {
        "overdue": [],
        "delayed": [],
        "unconfirmed": [],
        "pending": [],
        "invalid": [],
        "no_due": [],
    }
    for item in items:
        if item.status == "Completed":
            continue
        if item.due and item.due < today:
            groups["overdue"].append(item)
        if item.status == "Delayed":
            groups["delayed"].append(item)
        if item.unconfirmed_promise:
            groups["unconfirmed"].append(item)
        elif item.status == "Pending":
            groups["pending"].append(item)
        if item.status is None:
            groups["invalid"].append(item)
        if item.due is None:
            groups["no_due"].append(item)
    return groups


TITLES = {
    "overdue": "완료 예정일 경과",
    "delayed": "[지연] Delayed",
    "unconfirmed": "[약속 미확정]",
    "pending": "Pending (미결)",
    "invalid": "[확인 필요] 상태값 확인",
    "no_due": "완료 예정일 없음",
}


def _line(item: WorkItem, today: dt.date, key: str) -> str:
    who = item.target or item.case.party or "상대 미기재"
    text = f"#{item.no or '?'} {item.request} ({who}, 상태: {item.status_raw or '비어 있음'})"
    if key == "overdue" and item.due:
        text += f" - 예정일 {item.due.isoformat()}, {(today - item.due).days}일 경과"
    return text


def render(items: list[WorkItem], today: dt.date) -> str:
    groups = classify(items, today)
    out = [f"# 후속 조치 점검 ({today.isoformat()} 기준)", ""]

    cases = []
    for item in items:
        if not any(c is item.case for c in cases):
            cases.append(item.case)

    if not items:
        out.append("진행 중인 건에 요청 항목이 없습니다.")
        return "\n".join(out) + "\n"

    for case in cases:
        case_items = [i for i in items if i.case is case]
        out.append(f"## {case.title}")
        out.append("")
        any_group = False
        for key, title in TITLES.items():
            hits = [i for i in groups[key] if i.case is case]
            if not hits:
                continue
            any_group = True
            out.append(f"**{title}** {len(hits)}건")
            out.extend(f"- {_line(i, today, key)}" for i in hits)
            out.append("")
        if not any_group:
            out.append(f"요청 항목 {len(case_items)}건 모두 후속 조치가 필요 없습니다.")
            out.append("")
        if case.notices:
            out.append("**건 Notice**")
            out.extend(f"- {n}" for n in case.notices)
            out.append("")

    open_count = sum(1 for i in items if i.status != "Completed")
    out.append(
        f"전체 {len(items)}개 항목 중 미완료 {open_count}개, 예정일 경과 {len(groups['overdue'])}개, "
        f"약속 미확정 {len(groups['unconfirmed'])}개입니다."
    )
    return "\n".join(out) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("worklog", type=Path, help="03_작업_이력.md 경로")
    parser.add_argument("--today", type=dt.date.fromisoformat, default=dt.date.today(), help="기준일 (YYYY-MM-DD)")
    args = parser.parse_args(argv)
    sys.stdout.write(render(load_worklog(args.worklog), args.today))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
