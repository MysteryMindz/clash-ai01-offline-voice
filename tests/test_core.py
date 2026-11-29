import shutil
import socket
import unittest
from contextlib import contextmanager
from datetime import date
from pathlib import Path
from uuid import uuid4
from unittest.mock import patch

from offline_voice.core import GoalError, find_report, parse_goal, run_goal


TODAY = date(2026, 11, 29)
GOAL = "Find yesterday's physics lab report, copy its final table, and prepare a message draft for Arjun."


@contextmanager
def workdir():
    path = Path(__file__).resolve().parents[1] / ("test-work-" + uuid4().hex)
    path.mkdir()
    try:
        yield str(path)
    finally:
        shutil.rmtree(path)


def report(folder: Path, name="lab-a.txt", table="| Trial | Result |\n| --- | --- |\n| 1 | 42 |") -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / name
    path.write_text(f"Subject: Physics\nReport-Date: 2026-11-28\n\nFinal Table:\n{table}\n", encoding="utf-8")
    return path


class Desktop:
    def __init__(self, fail=False):
        self.opened = []
        self.fail = fail

    def show_source(self, path):
        self.opened.append(("source", path))
        if self.fail:
            raise RuntimeError("Explorer window was not observed")

    def write_draft(self, path, content):
        self.opened.append(("draft", path))
        path.write_text(content, encoding="utf-8")


class CoreTests(unittest.TestCase):
    def test_parse_goal_resolves_yesterday_and_recipient(self):
        self.assertEqual(parse_goal(GOAL, TODAY).recipient, "Arjun")
        self.assertEqual(parse_goal(GOAL, TODAY).report_date, date(2026, 11, 28))

    def test_parse_goal_accepts_unpunctuated_speech_transcript(self):
        spoken = "find yesterdays physics lab report copy its final table and prepare a message draft for arjun"
        parsed = parse_goal(spoken, TODAY)
        self.assertEqual((parsed.subject, parsed.report_date, parsed.recipient), ("Physics", date(2026, 11, 28), "Arjun"))

    def test_unsupported_goal_stops(self):
        with self.assertRaises(GoalError):
            parse_goal("Delete yesterday's physics report", TODAY)

    def test_missing_report_stops(self):
        with workdir() as tmp:
            with self.assertRaises(GoalError):
                find_report(Path(tmp), parse_goal(GOAL, TODAY))

    def test_ambiguous_report_stops(self):
        with workdir() as tmp:
            report(Path(tmp), "a.txt")
            report(Path(tmp), "b.txt")
            with self.assertRaises(GoalError):
                find_report(Path(tmp), parse_goal(GOAL, TODAY))

    def test_denial_leaves_no_draft(self):
        with workdir() as tmp:
            root = Path(tmp)
            report(root / "reports")
            desktop = Desktop()
            result = run_goal(GOAL, root / "reports", root / "drafts", lambda preview: False, desktop, TODAY)
            self.assertEqual(result.status, "denied")
            self.assertEqual(list((root / "drafts").glob("*")) if (root / "drafts").exists() else [], [])
            self.assertEqual(desktop.opened, [])

    def test_approved_draft_has_exact_table_and_verified_state(self):
        with workdir() as tmp:
            root = Path(tmp)
            source = report(root / "reports", "renamed-anything.txt")
            desktop = Desktop()
            result = run_goal(GOAL, root / "reports", root / "drafts", lambda preview: True, desktop, TODAY)
            self.assertEqual(result.status, "completed", result.trace)
            self.assertIn("| 1 | 42 |", result.draft.read_text(encoding="utf-8"))
            self.assertIn("To: Arjun", result.draft.read_text(encoding="utf-8"))
            self.assertEqual(desktop.opened, [("source", source), ("draft", result.draft)])

    def test_bad_table_fails_before_approval(self):
        with workdir() as tmp:
            root = Path(tmp)
            report(root / "reports", table="not a table")
            result = run_goal(GOAL, root / "reports", root / "drafts", lambda preview: self.fail("approval must not run"), Desktop(), TODAY)
            self.assertEqual(result.status, "failed")
            self.assertIn("table", result.error.lower())

    def test_desktop_failure_reports_partial_state(self):
        with workdir() as tmp:
            root = Path(tmp)
            report(root / "reports")
            result = run_goal(GOAL, root / "reports", root / "drafts", lambda preview: True, Desktop(fail=True), TODAY)
            self.assertEqual(result.status, "failed")
            self.assertFalse(result.draft.exists())
            self.assertIn("Explorer", result.error)

    def test_end_state_detects_draft_tampering(self):
        class TamperingDesktop(Desktop):
            def write_draft(self, path, content):
                path.write_text("wrong content", encoding="utf-8")

        with workdir() as tmp:
            root = Path(tmp)
            report(root / "reports")
            result = run_goal(GOAL, root / "reports", root / "drafts", lambda preview: True, TamperingDesktop(), TODAY)
            self.assertEqual(result.status, "failed")
            self.assertIn("verification", result.error)

    def test_core_never_needs_network(self):
        with workdir() as tmp:
            root = Path(tmp)
            report(root / "reports")
            with patch.object(socket, "socket", side_effect=AssertionError("network attempted")):
                result = run_goal(GOAL, root / "reports", root / "drafts", lambda preview: True, Desktop(), TODAY)
            self.assertEqual(result.status, "completed", result.trace)


if __name__ == "__main__":
    unittest.main()
