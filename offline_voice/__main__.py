"""CLI for the bounded offline desktop workflow."""

from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from datetime import date, timedelta
from pathlib import Path

from .core import run_goal
from .desktop import WindowsDesktop
from .speech import SpeechUnavailable, transcribe_microphone, transcribe_wav


def _approve(preview: str) -> bool:
    print("\nLocal draft preview (nothing will be sent):\n")
    print(preview)
    return input("Create this local draft? Type YES: ").strip() == "YES"


def _seed_demo(root: Path) -> tuple[Path, Path]:
    reports = root / "reports"
    drafts = root / "drafts"
    reports.mkdir(parents=True, exist_ok=True)
    stamp = (date.today() - timedelta(days=1)).isoformat()
    source = reports / f"fictional-lab-{stamp}.txt"
    if not source.exists():
        source.write_text(
            f"Subject: Physics\nReport-Date: {stamp}\n\nFictional pendulum measurements.\n\n"
            "Final Table:\n| Trial | Period (s) |\n| --- | --- |\n| 1 | 1.42 |\n| 2 | 1.41 |\n",
            encoding="utf-8",
        )
    return reports, drafts


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="AI-01 bounded offline voice-to-local-draft controller")
    subcommands = parser.add_subparsers(dest="command", required=True)
    run = subcommands.add_parser("run", help="Run against an existing local report folder")
    run.add_argument("--reports", type=Path, required=True)
    run.add_argument("--drafts", type=Path, required=True)
    input_group = run.add_mutually_exclusive_group(required=True)
    input_group.add_argument("--text")
    input_group.add_argument("--wav", type=Path)
    input_group.add_argument("--mic", action="store_true")
    run.add_argument("--model", type=Path, help="Preinstalled local Vosk model for WAV or microphone input")
    run.add_argument("--trace-json", type=Path)
    demo = subcommands.add_parser("demo", help="Seed fictional reports and run with typed input")
    demo.add_argument("--root", type=Path, default=Path("demo_workspace"))
    subcommands.add_parser("check", help="Show optional local speech dependency status")
    args = parser.parse_args(argv)
    if args.command == "check":
        print(json.dumps({"windows": sys.platform == "win32", "vosk_installed": importlib.util.find_spec("vosk") is not None, "sounddevice_installed": importlib.util.find_spec("sounddevice") is not None}))
        return 0
    if args.command == "demo":
        reports, drafts = _seed_demo(args.root)
        text = "Find yesterday's physics lab report, copy its final table, and prepare a message draft for Arjun."
        print(f"Synthetic demo source folder: {reports.resolve()}")
    else:
        reports, drafts = args.reports, args.drafts
        try:
            if args.text is not None:
                text = args.text
            elif args.model is None:
                raise SpeechUnavailable("--model is required for local speech input.")
            elif args.wav:
                text = transcribe_wav(args.wav, args.model)
            else:
                text = transcribe_microphone(args.model)
        except SpeechUnavailable as exc:
            print(f"Speech unavailable: {exc}", file=sys.stderr)
            return 2
    print(f"Input: {text}")
    try:
        desktop = WindowsDesktop()
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    result = run_goal(text, reports, drafts, _approve, desktop)
    for event in result.trace:
        print(event)
    print(f"STATUS: {result.status.upper()}")
    if result.error:
        print(f"ERROR: {result.error}", file=sys.stderr)
    if args.command == "run" and args.trace_json:
        args.trace_json.write_text(json.dumps({"status": result.status, "trace": result.trace, "source": str(result.source) if result.source else None, "draft": str(result.draft) if result.draft else None, "error": result.error}, indent=2), encoding="utf-8")
    return 0 if result.status == "completed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
