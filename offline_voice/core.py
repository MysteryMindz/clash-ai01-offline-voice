"""Bounded local lab-report to draft workflow. No network or background sends."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
from typing import Callable, Protocol


class GoalError(ValueError):
    """A goal cannot be executed safely within this workflow."""


@dataclass(frozen=True)
class Goal:
    subject: str
    report_date: date
    recipient: str


@dataclass
class Result:
    status: str
    trace: list[str] = field(default_factory=list)
    draft: Path | None = None
    source: Path | None = None
    error: str | None = None


class Desktop(Protocol):
    def show_source(self, path: Path) -> None: ...
    def write_draft(self, path: Path, content: str) -> None: ...


GOAL_PATTERN = re.compile(
    r"^find yesterday(?:['\u2019]?s) (?P<subject>[a-z][a-z -]{1,30}) lab report,? "
    r"copy its final table,? and prepare a message draft for (?P<recipient>[a-z][a-z ]{0,39})\.?$",
    re.IGNORECASE,
)


def parse_goal(text: str, today: date | None = None) -> Goal:
    """Parse only the supported report-to-local-draft action schema."""
    match = GOAL_PATTERN.fullmatch(" ".join(text.strip().split()))
    if not match:
        raise GoalError("Unsupported goal. Say: Find yesterday's <subject> lab report, copy its final table, and prepare a message draft for <name>.")
    recipient = match["recipient"].strip().title()
    subject = match["subject"].strip().title()
    if not recipient or not subject:
        raise GoalError("A subject and recipient are required.")
    return Goal(subject, (today or date.today()) - timedelta(days=1), recipient)


def _read_report(path: Path) -> str:
    if path.is_symlink() or path.stat().st_size > 1_000_000:
        raise GoalError(f"Unsafe report file: {path.name}")
    return path.read_text(encoding="utf-8")


def find_report(root: Path, goal: Goal) -> Path:
    """Select exactly one TXT report by current metadata, independent of name."""
    root = Path(root)
    if not root.is_dir():
        raise GoalError(f"Report folder missing: {root}")
    matches: list[Path] = []
    files = list(root.rglob("*.txt"))
    if len(files) > 200:
        raise GoalError("Too many reports to scan safely (limit 200).")
    for path in files:
        try:
            content = _read_report(path)
        except (OSError, UnicodeError, GoalError):
            continue
        subject = re.search(r"^Subject:\s*(.+)\s*$", content, re.MULTILINE | re.IGNORECASE)
        report_date = re.search(r"^Report-Date:\s*(\d{4}-\d{2}-\d{2})\s*$", content, re.MULTILINE | re.IGNORECASE)
        if subject and report_date and subject[1].strip().casefold() == goal.subject.casefold() and report_date[1] == goal.report_date.isoformat():
            matches.append(path)
    if not matches:
        raise GoalError(f"No {goal.subject} report dated {goal.report_date.isoformat()} in {root}.")
    if len(matches) != 1:
        raise GoalError(f"Ambiguous source: {len(matches)} matching reports: {', '.join(p.name for p in matches)}.")
    return matches[0]


def extract_final_table(path: Path) -> str:
    lines = _read_report(path).splitlines()
    markers = [i for i, line in enumerate(lines) if line.strip().casefold() == "final table:"]
    if len(markers) != 1:
        raise GoalError("Report must have exactly one 'Final Table:' section.")
    rows: list[str] = []
    for line in lines[markers[0] + 1:]:
        if not line.strip():
            if rows:
                break
            continue
        if not line.strip().startswith("|") or not line.strip().endswith("|"):
            break
        rows.append(line.strip())
    if len(rows) < 3 or not re.fullmatch(r"\|[\s:|-]+\|", rows[1]):
        raise GoalError("Final table is missing or malformed (Markdown header, separator, and data row required).")
    columns = rows[0].count("|")
    if columns < 3 or any(row.count("|") != columns for row in rows):
        raise GoalError("Final table columns do not align.")
    return "\n".join(rows)


def make_plan(goal: Goal) -> list[str]:
    return [
        f"Find one {goal.subject} report dated {goal.report_date.isoformat()}",
        "Extract and validate its final table",
        f"Request approval to prepare a local draft for {goal.recipient}",
        "Open source location in Explorer and draft in Notepad",
        "Read saved draft and verify its contents",
    ]


def run_goal(
    text: str,
    root: Path,
    drafts: Path,
    approve: Callable[[str], bool],
    desktop: Desktop,
    today: date | None = None,
) -> Result:
    result = Result("failed")
    try:
        goal = parse_goal(text, today)
        plan = make_plan(goal)
        if len(plan) > 5:
            raise GoalError("Plan exceeds the five-step limit.")
        result.trace.extend(f"PLAN {i}: {step}" for i, step in enumerate(plan, 1))
        source = find_report(Path(root), goal)
        result.source = source
        result.trace.append(f"FOUND: {source}")
        table = extract_final_table(source)
        result.trace.append(f"EXTRACTED: {len(table.splitlines()) - 2} data row(s)")
        content = f"To: {goal.recipient}\nSubject: {goal.subject} lab report final table ({goal.report_date.isoformat()})\nStatus: LOCAL DRAFT - NOT SENT\n\n{table}\n"
        if not approve(content):
            result.status = "denied"
            result.trace.append("DENIED: no draft created and no desktop app opened")
            return result
        result.trace.append("APPROVED: local draft creation")
        drafts = Path(drafts)
        drafts.mkdir(parents=True, exist_ok=True)
        destination = drafts / f"draft-to-{goal.recipient.lower().replace(' ', '-')}-{goal.report_date.isoformat()}.txt"
        if destination.exists():
            raise GoalError(f"Draft already exists; refusing to overwrite: {destination}")
        result.draft = destination
        desktop.show_source(source)
        result.trace.append("OBSERVED: Explorer source window")
        destination.touch(exist_ok=False)
        desktop.write_draft(destination, content)
        result.trace.append("ACTED: entered content in Notepad and saved draft")
        if destination.read_text(encoding="utf-8") != content:
            raise GoalError("Saved draft failed end-state verification.")
        result.status = "completed"
        result.trace.append("VERIFIED: persisted draft matches approved source table and recipient; nothing sent")
    except (GoalError, OSError, UnicodeError, RuntimeError) as exc:
        result.error = str(exc)
        result.trace.append(f"STOPPED: {exc}")
    return result
