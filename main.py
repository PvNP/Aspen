#!/usr/bin/env python3
"""Staff PTO Calculator — Main entry point.

Fetches staff hours from Playground and calculates PTO accrual
for all preschool locations.

Usage:
    # Full automation: log into Playground, download reports, calculate PTO
    python main.py

    # Process an already-downloaded CSV (skip browser automation)
    python main.py --csv path/to/staff_hours.csv --location "Main Campus"

    # Specify a custom date range
    python main.py --start 2026-01-01 --end 2026-02-19

    # Run with visible browser (for debugging)
    python main.py --no-headless
"""

import argparse
import os
import sys
from datetime import date, datetime

import config
from pto_calculator import calculate_pto_from_csv, generate_pto_report, print_summary


def parse_date(date_str: str) -> date:
    """Parse a date string in YYYY-MM-DD format."""
    return datetime.strptime(date_str, "%Y-%m-%d").date()


def run_with_automation(args) -> None:
    """Full flow: log into Playground, download reports, calculate PTO."""
    # Import here so manual CSV mode doesn't require Playwright installed
    from playground_client import fetch_staff_hours

    start_date = parse_date(args.start) if args.start else None
    end_date = parse_date(args.end) if args.end else None

    if args.no_headless:
        config.HEADLESS = False

    print("Starting Playground automation...")
    csv_files = fetch_staff_hours(start_date=start_date, end_date=end_date)

    if not csv_files:
        print("ERROR: No reports were downloaded. Check your login credentials and try again.")
        sys.exit(1)

    all_staff = []
    for location_name, csv_path in csv_files.items():
        staff = calculate_pto_from_csv(
            csv_path,
            location_name=location_name,
            period_start=start_date,
            period_end=end_date,
        )
        all_staff.extend(staff)

    output_path = os.path.join(
        config.OUTPUT_DIR,
        f"pto_report_{date.today().isoformat()}.csv",
    )
    generate_pto_report(all_staff, output_path)
    print_summary(all_staff)
    print(f"Report saved to: {output_path}")


def run_with_csv(args) -> None:
    """Process a manually-exported CSV file."""
    csv_path = args.csv
    if not os.path.isfile(csv_path):
        print(f"ERROR: File not found: {csv_path}")
        sys.exit(1)

    location_name = args.location or os.path.splitext(os.path.basename(csv_path))[0]
    start_date = parse_date(args.start) if args.start else None
    end_date = parse_date(args.end) if args.end else None

    print(f"Processing CSV: {csv_path}")
    staff = calculate_pto_from_csv(
        csv_path,
        location_name=location_name,
        period_start=start_date,
        period_end=end_date,
    )

    output_path = os.path.join(
        config.OUTPUT_DIR,
        f"pto_report_{location_name.replace(' ', '_')}_{date.today().isoformat()}.csv",
    )
    generate_pto_report(staff, output_path)
    print_summary(staff)
    print(f"Report saved to: {output_path}")


def main():
    parser = argparse.ArgumentParser(
        description="Calculate staff PTO from Playground childcare app data.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python main.py                                  # Full automation
  python main.py --csv report.csv --location "HQ" # Process a CSV manually
  python main.py --start 2026-01-01 --end 2026-06-30
  python main.py --no-headless                    # Visible browser for debugging

PTO Policy:
  Accrual rate: 1 hour per 30 hours worked
  Annual cap:   40 hours per calendar year
        """,
    )
    parser.add_argument(
        "--csv",
        help="Path to a manually-exported staff hours CSV (skips browser automation).",
    )
    parser.add_argument(
        "--location",
        help="Location name (used with --csv). Defaults to the filename.",
    )
    parser.add_argument(
        "--start",
        help="Report start date (YYYY-MM-DD). Defaults to Jan 1 of current year.",
    )
    parser.add_argument(
        "--end",
        help="Report end date (YYYY-MM-DD). Defaults to today.",
    )
    parser.add_argument(
        "--no-headless",
        action="store_true",
        help="Run browser in visible mode (for debugging automation).",
    )

    args = parser.parse_args()

    if args.csv:
        run_with_csv(args)
    else:
        run_with_automation(args)


if __name__ == "__main__":
    main()
