#!/usr/bin/env python3
"""Badge Collector orchestrator — main entry point.

Usage:
    python orchestrator.py --dry-run            # Show planned actions for every phase
    python orchestrator.py --dry-run --phase 2  # Dry-run for a specific phase
    python orchestrator.py --phase 1            # Preview phase 1
    python orchestrator.py --phase 1 --yes      # Run phase 1 after confirmation
    python orchestrator.py --resume             # Preview retries for unfinished badges
    python orchestrator.py --status             # Show progress table
"""

import argparse
import sys
import traceback
from pathlib import Path

# Add scripts dir to path so imports work
sys.path.insert(0, str(Path(__file__).resolve().parent))

from badge_registry import get_badges_by_phase  # noqa: E402
from badge_tracker import (  # noqa: E402
    load_progress,
    print_status_table,
    set_resume,
    should_attempt,
)
from utils import badge_cli_confirmation, check_credentials, get_username  # noqa: E402

from shared import credentials, script  # noqa: E402


def dry_run(phases: list[int]) -> None:
    """Show what would be done without executing."""
    print("\n[DRY RUN] Planned actions:\n")
    total = 0
    for phase in phases:
        badges = get_badges_by_phase(phase)
        actionable = [b for b in badges if should_attempt(b.id)]
        if not actionable:
            continue
        print(f"  Phase {phase}: {len(actionable)} badge(s)")
        for badge in actionable:
            print(f"    - {badge.name}: {badge.description}")
            total += 1
    print(f"\n  Total: {total} badge(s) would be attempted\n")


def run_phase(phase: int, username: str) -> tuple[int, int]:
    """Run a single phase. Returns (attempted, succeeded)."""
    badges = get_badges_by_phase(phase)
    actionable = [b for b in badges if should_attempt(b.id)]

    if not actionable:
        print(f"\n  Phase {phase}: No badges to attempt (all earned/skipped)")
        return 0, 0

    print(f"\n{'=' * 60}")
    print(f"  Phase {phase}: Attempting {len(actionable)} badge(s)")
    print(f"{'=' * 60}\n")

    # Import the phase module (explicit imports for security auditability)
    if phase == 1:
        from phase_1_instant_api import run as phase_run
    elif phase == 2:
        from phase_2_competition import run as phase_run
    elif phase == 3:
        from phase_3_pipeline import run as phase_run
    elif phase == 4:
        from phase_4_browser import run as phase_run
    elif phase == 5:
        from phase_5_streaks import run as phase_run
    else:
        print(f"  Unknown phase: {phase}")
        return 0, 0

    attempted, succeeded = phase_run(username)
    print(f"\n  Phase {phase} complete: {succeeded}/{attempted} badges earned\n")
    return attempted, succeeded


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Kaggle Badge Collector")
    parser.add_argument("--phase", type=str, default=None, help="Phase to run: 1-5, or 'all'")
    parser.add_argument("--status", action="store_true", help="Show badge progress table")
    parser.add_argument(
        "--resume",
        action="store_true",
        help="Also retry badges left as attempting or skipped; "
        "runs every phase unless --phase is given",
    )
    parser.add_argument(
        "--dry-run", action="store_true", help="Show planned actions without executing"
    )

    script.add_yes(parser)
    flags = sys.argv[1:] if argv is None else argv
    args = parser.parse_args(flags)
    if args.yes and "--yes" not in flags:
        parser.error("confirmation requires the full --yes flag")

    # --status: just show progress
    if args.status:
        print_status_table()
        return script.EXIT_OK

    set_resume(args.resume)

    # Determine which phases to run. --dry-run and --resume cover every phase
    # when no --phase is given.
    if args.phase is None:
        if not (args.dry_run or args.resume):
            parser.print_help()
            return script.EXIT_OK
        args.phase = "all"

    if args.phase == "all":
        phases = [1, 2, 3, 4, 5]
    else:
        try:
            phases = [int(args.phase)]
        except (ValueError, TypeError):
            phases = []
        if not phases or phases[0] not in range(1, 6):
            print(f"Invalid phase: {args.phase}. Use 1-5 or 'all'.")
            return script.EXIT_FAILED

    # --dry-run: show what would be done
    if args.dry_run:
        dry_run(phases)
        return script.EXIT_OK

    if not args.yes:
        dry_run(phases)
    gate = script.write_gate(
        args.yes,
        action="run Kaggle badge phases",
        details=[
            ("phases", ", ".join(map(str, phases))),
            ("resume", "yes" if args.resume else "no"),
        ],
        cost="may use daily submission slots and notebook quota" if phases != [4] else "",
    )
    if gate is not None:
        return gate

    # Check credentials
    credentials.load_configured_env_file()
    print("Checking Kaggle credentials...")
    if not check_credentials():
        print("\n[ERROR] Kaggle credentials not configured.")
        print("Run `kaggle auth login`, set KAGGLE_API_TOKEN, or create ~/.kaggle/access_token")
        return script.EXIT_FAILED

    username = get_username()
    if not username:
        print("\n[ERROR] Could not determine the Kaggle username.")
        print("The Kaggle CLI did not sign in with the configured credential.")
        return script.EXIT_FAILED

    print(f"  Username: {username}")
    print(f"  Phases: {phases}")
    print(f"  Resume mode: {args.resume}")

    # Initialize progress file
    load_progress()

    # Run phases
    total_attempted = 0
    total_succeeded = 0

    phase_errors = 0
    for phase in phases:
        try:
            with badge_cli_confirmation(args.yes):
                attempted, succeeded = run_phase(phase, username)
            total_attempted += attempted
            total_succeeded += succeeded
        except Exception as e:
            phase_errors += 1
            print(f"\n  [ERROR] Phase {phase} failed: {e}")
            traceback.print_exc()
            continue

    # Final summary
    print(f"\n{'=' * 60}")
    print(f"  COMPLETE: {total_succeeded}/{total_attempted} badges earned")
    print(f"{'=' * 60}")
    print_status_table()
    return script.EXIT_FAILED if phase_errors else script.EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
