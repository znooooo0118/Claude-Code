"""03_작업_이력.md 파서.

'진행 중인 건' 아래의 건(### 제목)마다 요청 항목 표를 읽어 WorkItem 목록으로 돌려준다.
표의 열은 이름으로 찾으므로, 템플릿의 8열 표와 담당자·완료 여부가 빠진 6열 표를 모두 읽는다.
"""

from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass, field
from pathlib import Path

STATUSES = ("Requested", "Confirmed", "In Progress", "Completed", "Pending", "Delayed")
AREAS = ("Production", "Purchasing", "Delivery", "Quality", "Follow-up")
NOTICE_TAGS = ("[확인 필요]", "[미결 사항]", "[재확인 필요]", "[주의]", "[지연]", "[약속 미확정]")

# 표 머리글 → 필드 이름. 머리글은 공백을 지우고 소문자로 바꾼 뒤 비교한다.
HEADER_ALIASES = {
    "no": ("#", "no", "번호"),
    "request": ("요청내용",),
    "target": ("요청대상",),
    "reply": ("상대방답변(원문요지)", "상대방답변", "답변"),
    "status": ("상태",),
    "owner": ("담당자",),
    "due": ("완료예정일",),
    "done": ("완료여부",),
}

_DATE_RE = re.compile(r"(\d{4})-(\d{1,2})-(\d{1,2})")


@dataclass
class Case:
    title: str
    party: str = ""
    area_label: str = ""
    name: str = ""
    start_date: dt.date | None = None
    areas: list[str] = field(default_factory=list)
    notices: list[str] = field(default_factory=list)


@dataclass
class WorkItem:
    case: Case
    no: str
    request: str
    target: str
    reply: str
    status_raw: str
    status: str | None  # 여섯 가지 상태 중 하나, 판단할 수 없으면 None
    status_note: str  # 정규화하며 덜어 낸 내용 (괄호 설명, 태그 등)
    owner: str
    due_raw: str
    due: dt.date | None
    done: str

    @property
    def unconfirmed_promise(self) -> bool:
        return "[약속 미확정]" in self.status_raw


def parse_date(text: str) -> dt.date | None:
    m = _DATE_RE.search(text or "")
    if not m:
        return None
    try:
        return dt.date(int(m[1]), int(m[2]), int(m[3]))
    except ValueError:
        return None


def normalize_status(raw: str) -> tuple[str | None, str]:
    """상태 칸의 글을 (정규 상태, 덜어 낸 설명)으로 나눈다.

    - "Pending (시정조치 요청)" → ("Pending", "시정조치 요청")
    - "[약속 미확정]"           → ("Pending", "[약속 미확정]")  상대가 확정하지 않았으므로 미결로 본다
    - "Requested 전"           → (None, "Requested 전")      아직 요청 전이라 여섯 상태 어디에도 맞지 않는다
    """
    text = (raw or "").strip()
    if not text:
        return None, ""
    for status in STATUSES:
        m = re.fullmatch(rf"{re.escape(status)}\s*(?:\((.*)\))?", text, flags=re.IGNORECASE)
        if m:
            return status, (m[1] or "").strip()
    if text == "[약속 미확정]":
        return "Pending", text
    return None, text


def _clean(cell: str) -> str:
    return cell.strip().replace("<br>", "\n")


def _split_row(line: str) -> list[str]:
    body = line.strip()
    if body.startswith("|"):
        body = body[1:]
    if body.endswith("|"):
        body = body[:-1]
    return [_clean(c) for c in body.split("|")]


def _map_headers(cells: list[str]) -> dict[str, int] | None:
    keys = [re.sub(r"\s+", "", c).lower() for c in cells]
    mapping: dict[str, int] = {}
    for fname, aliases in HEADER_ALIASES.items():
        for i, k in enumerate(keys):
            if k in aliases:
                mapping[fname] = i
                break
    # 요청 항목 표만 고른다. 변경 이력 표(날짜/변경 전/변경 후)는 건너뛴다.
    if "request" in mapping and "status" in mapping:
        return mapping
    return None


def _parse_heading(title: str) -> Case:
    case = Case(title=title)
    parts = [p.strip() for p in re.split(r"\s+[–—-]\s+", title, maxsplit=2)]
    if len(parts) == 3:
        case.party, case.area_label, case.name = parts
    else:
        case.name = title
    return case


def _is_placeholder(title: str) -> bool:
    return title.startswith("[상대명]")


def parse_worklog(text: str) -> list[WorkItem]:
    items: list[WorkItem] = []
    in_progress_section = False
    case: Case | None = None
    header: dict[str, int] | None = None
    in_table = False  # 표 안에 있는지. 요청 항목 표가 아니면 header는 None으로 남는다.
    in_notice = False

    for line in text.splitlines():
        stripped = line.strip()

        if stripped.startswith("## "):
            in_progress_section = stripped[3:].strip().startswith("진행 중")
            case, header, in_table, in_notice = None, None, False, False
            continue
        if not in_progress_section:
            continue

        if stripped.startswith("### "):
            title = stripped[4:].strip()
            case = None if _is_placeholder(title) else _parse_heading(title)
            header, in_table, in_notice = None, False, False
            continue
        if case is None:
            continue

        if stripped.startswith("- 시작일:"):
            case.start_date = parse_date(stripped)
            continue
        if stripped.startswith("- 관리 영역:"):
            value = stripped.split(":", 1)[1]
            found = [(value.lower().find(a.lower()), a) for a in AREAS]
            case.areas = [a for pos, a in sorted(found) if pos >= 0]
            continue
        if stripped.startswith("**Notice"):
            in_notice, header, in_table = True, None, False
            continue
        if in_notice and stripped.startswith("- "):
            note = stripped[2:].strip()
            if any(note.startswith(tag) and note != tag for tag in NOTICE_TAGS):
                case.notices.append(note)
            continue

        if stripped.startswith("|"):
            in_notice = False
            cells = _split_row(stripped)
            if not in_table:
                in_table = True
                header = _map_headers(cells)
                continue
            if header is None:
                continue  # 변경 이력 등 다른 표
            if all(re.fullmatch(r":?-{3,}:?", c) for c in cells if c):
                continue

            def get(fname: str) -> str:
                idx = header.get(fname)  # type: ignore[union-attr]
                return cells[idx] if idx is not None and idx < len(cells) else ""

            request = get("request")
            if not request:
                continue  # 빈 템플릿 행
            status_raw = get("status")
            status, note = normalize_status(status_raw)
            due_raw = get("due")
            items.append(
                WorkItem(
                    case=case,
                    no=get("no"),
                    request=request,
                    target=get("target"),
                    reply=get("reply"),
                    status_raw=status_raw,
                    status=status,
                    status_note=note,
                    owner=get("owner"),
                    due_raw=due_raw,
                    due=parse_date(due_raw),
                    done=get("done"),
                )
            )
            continue

        in_table, header = False, None  # 표가 아닌 줄(빈 줄 포함)은 표를 끝낸다

    return items


def load_worklog(path: str | Path) -> list[WorkItem]:
    return parse_worklog(Path(path).read_text(encoding="utf-8"))
