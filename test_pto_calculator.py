"""Tests for PTO calculation engine."""

import csv
import os
import tempfile
from datetime import date

import config
from pto_calculator import calculate_pto_from_csv, generate_pto_report, StaffPTO


def _write_sample_csv(path: str, headers: list[str], rows: list[list[str]]) -> None:
    """Write a sample CSV for testing."""
    with open(path, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(headers)
        writer.writerows(rows)


def test_basic_accrual():
    """Staff who worked 300 hours should accrue 10 PTO hours (300/30=10)."""
    with tempfile.NamedTemporaryFile(suffix=".csv", mode="w", delete=False) as f:
        path = f.name

    _write_sample_csv(path, ["Staff Name", "Total Hours"], [
        ["Alice Johnson", "300"],
        ["Bob Smith", "600"],
        ["Carol Davis", "150"],
    ])

    results = calculate_pto_from_csv(path, location_name="Sunnyvale")
    os.unlink(path)

    alice = next(s for s in results if s.name == "Alice Johnson")
    bob = next(s for s in results if s.name == "Bob Smith")
    carol = next(s for s in results if s.name == "Carol Davis")

    assert alice.total_hours_worked == 300.0
    assert alice.pto_accrued == 10.0, f"Expected 10.0, got {alice.pto_accrued}"

    assert bob.total_hours_worked == 600.0
    assert bob.pto_accrued == 20.0, f"Expected 20.0, got {bob.pto_accrued}"

    assert carol.total_hours_worked == 150.0
    assert carol.pto_accrued == 5.0, f"Expected 5.0, got {carol.pto_accrued}"

    print("PASS: test_basic_accrual")


def test_cap_at_40():
    """Staff who worked enough to exceed 40 PTO hours should be capped at 40."""
    with tempfile.NamedTemporaryFile(suffix=".csv", mode="w", delete=False) as f:
        path = f.name

    _write_sample_csv(path, ["Employee Name", "Hours Worked"], [
        ["Diana Prince", "1500"],  # 1500/30 = 50, should cap at 40
        ["Clark Kent", "1200"],    # 1200/30 = 40, exactly at cap
        ["Bruce Wayne", "1199"],   # 1199/30 = 39.97, just under cap
    ])

    results = calculate_pto_from_csv(path, location_name="Metropolis")
    os.unlink(path)

    diana = next(s for s in results if s.name == "Diana Prince")
    clark = next(s for s in results if s.name == "Clark Kent")
    bruce = next(s for s in results if s.name == "Bruce Wayne")

    assert diana.pto_accrued == 40.0, f"Diana expected 40.0 (capped), got {diana.pto_accrued}"
    assert clark.pto_accrued == 40.0, f"Clark expected 40.0, got {clark.pto_accrued}"
    assert bruce.pto_accrued == 39.97, f"Bruce expected 39.97, got {bruce.pto_accrued}"

    print("PASS: test_cap_at_40")


def test_pto_balance_with_usage():
    """PTO balance = accrued - used."""
    with tempfile.NamedTemporaryFile(suffix=".csv", mode="w", delete=False) as f:
        path = f.name

    _write_sample_csv(path, ["Name", "Total Hours", "PTO Hours"], [
        ["Eve Adams", "600", "8"],     # 20 accrued, 8 used, 12 balance
        ["Frank Miller", "300", "15"], # 10 accrued, 15 used, 0 balance (floor at 0)
    ])

    results = calculate_pto_from_csv(path, location_name="Oakville")
    os.unlink(path)

    eve = next(s for s in results if s.name == "Eve Adams")
    frank = next(s for s in results if s.name == "Frank Miller")

    assert eve.pto_balance == 12.0, f"Eve expected balance 12.0, got {eve.pto_balance}"
    assert frank.pto_balance == 0.0, f"Frank expected balance 0.0, got {frank.pto_balance}"

    print("PASS: test_pto_balance_with_usage")


def test_overtime_included():
    """Overtime hours should be counted toward PTO accrual."""
    with tempfile.NamedTemporaryFile(suffix=".csv", mode="w", delete=False) as f:
        path = f.name

    _write_sample_csv(path, ["Staff Name", "Regular Hours", "Overtime Hours"], [
        ["Grace Lee", "270", "30"],  # 300 total, 10 PTO
    ])

    results = calculate_pto_from_csv(path, location_name="Riverside")
    os.unlink(path)

    grace = results[0]
    assert grace.total_hours_worked == 300.0, f"Expected 300.0, got {grace.total_hours_worked}"
    assert grace.pto_accrued == 10.0, f"Expected 10.0, got {grace.pto_accrued}"

    print("PASS: test_overtime_included")


def test_hhmm_format():
    """Hours in HH:MM format should be parsed correctly."""
    with tempfile.NamedTemporaryFile(suffix=".csv", mode="w", delete=False) as f:
        path = f.name

    _write_sample_csv(path, ["Name", "Total Hours"], [
        ["Hank Pym", "300:00"],  # 300 hours exactly
        ["Janet Van", "150:30"], # 150.5 hours
    ])

    results = calculate_pto_from_csv(path, location_name="Lab")
    os.unlink(path)

    hank = next(s for s in results if s.name == "Hank Pym")
    janet = next(s for s in results if s.name == "Janet Van")

    assert hank.total_hours_worked == 300.0, f"Expected 300.0, got {hank.total_hours_worked}"
    assert janet.total_hours_worked == 150.5, f"Expected 150.5, got {janet.total_hours_worked}"

    print("PASS: test_hhmm_format")


def test_report_generation():
    """Output CSV report should be generated with correct structure."""
    staff = [
        StaffPTO(name="Test User", location="Test Location",
                 total_hours_worked=600, pto_accrued=20.0,
                 pto_used=5.0, pto_balance=15.0,
                 period_start="2026-01-01", period_end="2026-02-19"),
    ]

    with tempfile.NamedTemporaryFile(suffix=".csv", delete=False) as f:
        output_path = f.name

    generate_pto_report(staff, output_path)

    with open(output_path, newline="") as f:
        reader = csv.DictReader(f)
        rows = list(reader)

    os.unlink(output_path)

    assert len(rows) == 1
    row = rows[0]
    assert row["Staff Name"] == "Test User"
    assert row["Location"] == "Test Location"
    assert float(row["PTO Accrued (hrs)"]) == 20.0
    assert float(row["PTO Used (hrs)"]) == 5.0
    assert float(row["PTO Balance (hrs)"]) == 15.0
    assert float(row["PTO Cap (hrs)"]) == 40.0

    print("PASS: test_report_generation")


def test_multi_location_report():
    """Report should handle staff from multiple locations."""
    staff = [
        StaffPTO(name="Alice", location="Campus A",
                 total_hours_worked=300, pto_accrued=10.0,
                 pto_used=2.0, pto_balance=8.0,
                 period_start="2026-01-01", period_end="2026-02-19"),
        StaffPTO(name="Bob", location="Campus B",
                 total_hours_worked=450, pto_accrued=15.0,
                 pto_used=0.0, pto_balance=15.0,
                 period_start="2026-01-01", period_end="2026-02-19"),
        StaffPTO(name="Carol", location="Campus A",
                 total_hours_worked=900, pto_accrued=30.0,
                 pto_used=10.0, pto_balance=20.0,
                 period_start="2026-01-01", period_end="2026-02-19"),
    ]

    with tempfile.NamedTemporaryFile(suffix=".csv", delete=False) as f:
        output_path = f.name

    generate_pto_report(staff, output_path)

    with open(output_path, newline="") as f:
        reader = csv.DictReader(f)
        rows = list(reader)

    os.unlink(output_path)

    assert len(rows) == 3
    # Should be sorted by location then name
    assert rows[0]["Staff Name"] == "Alice"
    assert rows[0]["Location"] == "Campus A"
    assert rows[1]["Staff Name"] == "Carol"
    assert rows[1]["Location"] == "Campus A"
    assert rows[2]["Staff Name"] == "Bob"
    assert rows[2]["Location"] == "Campus B"

    print("PASS: test_multi_location_report")


if __name__ == "__main__":
    test_basic_accrual()
    test_cap_at_40()
    test_pto_balance_with_usage()
    test_overtime_included()
    test_hhmm_format()
    test_report_generation()
    test_multi_location_report()
    print("\nAll tests passed!")
