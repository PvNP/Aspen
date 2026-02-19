"""PTO calculation engine.

Reads staff hours data (from Playground CSV exports) and computes
PTO accrual, usage, and remaining balance for each staff member.

Policy:
  - Accrual rate: 1 hour PTO per 30 hours worked
  - Annual cap: 40 hours PTO per year
  - Year resets on January 1 (calendar year)
"""

import csv
import os
from dataclasses import dataclass, field
from datetime import date

import config


@dataclass
class StaffPTO:
    """PTO summary for a single staff member."""
    name: str
    location: str
    total_hours_worked: float = 0.0
    pto_accrued: float = 0.0
    pto_used: float = 0.0
    pto_balance: float = 0.0
    pto_cap: float = config.PTO_ANNUAL_CAP
    period_start: str = ""
    period_end: str = ""


def _normalize_column(header: str) -> str:
    """Normalize a CSV column header for matching."""
    return header.strip().lower().replace(" ", "_").replace("-", "_")


def _find_column(headers: list[str], candidates: list[str]) -> int | None:
    """Find the index of a column matching any of the candidate names.

    Uses word-boundary-aware matching to avoid false positives
    (e.g. 'ot' should not match 'total_hours').
    """
    normalized = [_normalize_column(h) for h in headers]

    # Pass 1: exact match
    for candidate in candidates:
        candidate_norm = _normalize_column(candidate)
        for i, h in enumerate(normalized):
            if h == candidate_norm:
                return i

    # Pass 2: word-boundary match (split on underscores)
    for candidate in candidates:
        candidate_words = set(_normalize_column(candidate).split("_"))
        for i, h in enumerate(normalized):
            header_words = set(h.split("_"))
            if candidate_words.issubset(header_words):
                return i

    return None


def _parse_hours(value: str) -> float:
    """Parse an hours value from a CSV cell, handling various formats."""
    if not value:
        return 0.0
    cleaned = value.strip().replace(",", "").replace("h", "").replace("hrs", "")
    # Handle HH:MM format
    if ":" in cleaned:
        parts = cleaned.split(":")
        try:
            hours = float(parts[0])
            minutes = float(parts[1]) / 60
            return hours + minutes
        except ValueError:
            return 0.0
    try:
        return float(cleaned)
    except ValueError:
        return 0.0


def calculate_pto_from_csv(
    csv_path: str,
    location_name: str = "",
    period_start: date | None = None,
    period_end: date | None = None,
) -> list[StaffPTO]:
    """Calculate PTO for each staff member from a Playground CSV export.

    Args:
        csv_path: Path to the downloaded staff hours CSV.
        location_name: Name of the preschool location.
        period_start: Report period start date.
        period_end: Report period end date.

    Returns:
        List of StaffPTO records, one per staff member.
    """
    if period_start is None:
        period_start = date(date.today().year, 1, 1)
    if period_end is None:
        period_end = date.today()

    results = []

    with open(csv_path, newline="", encoding="utf-8-sig") as f:
        reader = csv.reader(f)
        headers = next(reader)

        # Identify relevant columns by trying common Playground header names
        name_col = _find_column(headers, [
            "name", "staff_name", "employee", "employee_name",
            "staff", "full_name", "first_name",
        ])
        hours_col = _find_column(headers, [
            "total_hours", "hours_worked", "regular_hours",
            "total", "hours", "logged_hours", "reg_hours",
        ])
        pto_used_col = _find_column(headers, [
            "pto", "pto_hours", "pto_used", "paid_time_off",
            "vacation", "time_off", "absence_hours",
        ])
        overtime_col = _find_column(headers, [
            "overtime", "overtime_hours", "ot_hours", "ot",
        ])

        if name_col is None:
            raise ValueError(
                f"Could not find a staff name column in {csv_path}. "
                f"Headers found: {headers}"
            )
        if hours_col is None:
            raise ValueError(
                f"Could not find an hours worked column in {csv_path}. "
                f"Headers found: {headers}"
            )

        for row in reader:
            if not row or not row[name_col].strip():
                continue

            staff_name = row[name_col].strip()
            hours_worked = _parse_hours(row[hours_col])

            # Include overtime in total hours if present
            if overtime_col is not None and overtime_col < len(row):
                hours_worked += _parse_hours(row[overtime_col])

            pto_used = 0.0
            if pto_used_col is not None and pto_used_col < len(row):
                pto_used = _parse_hours(row[pto_used_col])

            # Calculate PTO accrued: 1 hour per 30 hours worked
            pto_accrued_raw = hours_worked * config.PTO_ACCRUAL_RATE
            pto_accrued = min(pto_accrued_raw, config.PTO_ANNUAL_CAP)

            # Balance = accrued minus used (floored at 0)
            pto_balance = max(0.0, pto_accrued - pto_used)

            results.append(StaffPTO(
                name=staff_name,
                location=location_name,
                total_hours_worked=round(hours_worked, 2),
                pto_accrued=round(pto_accrued, 2),
                pto_used=round(pto_used, 2),
                pto_balance=round(pto_balance, 2),
                period_start=period_start.isoformat(),
                period_end=period_end.isoformat(),
            ))

    return results


def generate_pto_report(
    all_staff: list[StaffPTO],
    output_path: str,
) -> str:
    """Write a PTO summary CSV report.

    Args:
        all_staff: List of StaffPTO records (may span multiple locations).
        output_path: File path for the output CSV.

    Returns:
        The output file path.
    """
    os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)

    fieldnames = [
        "Location",
        "Staff Name",
        "Period Start",
        "Period End",
        "Total Hours Worked",
        "PTO Accrued (hrs)",
        "PTO Used (hrs)",
        "PTO Balance (hrs)",
        "PTO Cap (hrs)",
        "Hours Until Next PTO Hour",
    ]

    with open(output_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()

        for s in sorted(all_staff, key=lambda x: (x.location, x.name)):
            # Calculate hours remaining until the next PTO hour accrues
            fractional = (s.pto_accrued * 30) % 30
            hours_until_next = round(30 - fractional, 2) if fractional > 0 else 30.0
            if s.pto_accrued >= config.PTO_ANNUAL_CAP:
                hours_until_next = 0.0  # Already at cap

            writer.writerow({
                "Location": s.location,
                "Staff Name": s.name,
                "Period Start": s.period_start,
                "Period End": s.period_end,
                "Total Hours Worked": s.total_hours_worked,
                "PTO Accrued (hrs)": s.pto_accrued,
                "PTO Used (hrs)": s.pto_used,
                "PTO Balance (hrs)": s.pto_balance,
                "PTO Cap (hrs)": s.pto_cap,
                "Hours Until Next PTO Hour": hours_until_next,
            })

    return output_path


def print_summary(all_staff: list[StaffPTO]) -> None:
    """Print a formatted PTO summary to the console."""
    current_location = None

    print("\n" + "=" * 80)
    print("STAFF PTO SUMMARY")
    print("=" * 80)
    print(f"Accrual Rate: 1 hour PTO per 30 hours worked")
    print(f"Annual Cap: {config.PTO_ANNUAL_CAP} hours")
    print(f"PTO Year: Calendar year (Jan 1 reset)")
    print("=" * 80)

    for s in sorted(all_staff, key=lambda x: (x.location, x.name)):
        if s.location != current_location:
            current_location = s.location
            print(f"\n--- {current_location} ---")
            print(f"{'Name':<25} {'Worked':>8} {'Accrued':>8} {'Used':>6} {'Balance':>8} {'Cap':>5}")
            print("-" * 70)

        cap_indicator = " [CAPPED]" if s.pto_accrued >= config.PTO_ANNUAL_CAP else ""
        print(
            f"{s.name:<25} "
            f"{s.total_hours_worked:>8.1f} "
            f"{s.pto_accrued:>8.2f} "
            f"{s.pto_used:>6.1f} "
            f"{s.pto_balance:>8.2f} "
            f"{s.pto_cap:>5.0f}"
            f"{cap_indicator}"
        )

    print("\n" + "=" * 80)
    print(f"Total staff: {len(all_staff)}")
    total_accrued = sum(s.pto_accrued for s in all_staff)
    total_used = sum(s.pto_used for s in all_staff)
    print(f"Total PTO accrued across all staff: {total_accrued:.2f} hrs")
    print(f"Total PTO used across all staff: {total_used:.2f} hrs")
    print("=" * 80 + "\n")
