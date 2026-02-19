"""Browser automation client for Playground (app.tryplayground.com).

Uses Playwright to log in, navigate to staff hours reports,
and download CSV exports for each location.
"""

import os
import glob
import time
from datetime import date
from playwright.sync_api import sync_playwright, Page, Browser

import config


def _find_chromium_executable() -> str | None:
    """Find a usable Chromium executable from Playwright's cache.

    Handles version mismatches between the installed Playwright package
    and pre-downloaded browser binaries.
    """
    cache_dir = os.path.expanduser("~/.cache/ms-playwright")
    if not os.path.isdir(cache_dir):
        return None

    # Look for any chromium installation (prefer full chromium over headless shell)
    for entry in sorted(os.listdir(cache_dir), reverse=True):
        if entry.startswith("chromium-"):
            candidate = os.path.join(cache_dir, entry, "chrome-linux", "chrome")
            if os.path.isfile(candidate):
                return candidate

    for entry in sorted(os.listdir(cache_dir), reverse=True):
        if entry.startswith("chromium_headless_shell"):
            candidate = os.path.join(cache_dir, entry, "chrome-linux", "headless_shell")
            if os.path.isfile(candidate):
                return candidate

    return None


def _ensure_dirs():
    os.makedirs(config.DOWNLOAD_DIR, exist_ok=True)
    os.makedirs(config.OUTPUT_DIR, exist_ok=True)


def _login(page: Page) -> None:
    """Log in to the Playground dashboard."""
    page.goto(config.PLAYGROUND_LOGIN_URL, wait_until="networkidle")
    page.fill('input[type="email"]', config.PLAYGROUND_EMAIL)
    page.fill('input[type="password"]', config.PLAYGROUND_PASSWORD)
    page.click('button[type="submit"]')
    # Wait for dashboard to load after login
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(3000)


def _get_locations(page: Page) -> list[dict]:
    """Retrieve the list of locations/centers from the dashboard.

    Returns a list of dicts with 'name' and 'id' keys.
    Playground's dashboard typically shows a location switcher
    when multiple centers exist.
    """
    locations = []

    # Look for location/center switcher elements
    # Playground uses a dropdown or sidebar for multi-location accounts
    switcher = page.query_selector(
        '[data-testid="location-switcher"], '
        '.location-selector, '
        '.center-selector, '
        '[class*="location" i][class*="switch" i], '
        '[class*="center" i][class*="switch" i]'
    )

    if switcher:
        switcher.click()
        page.wait_for_timeout(1000)

        # Get all location options
        options = page.query_selector_all(
            '[data-testid="location-option"], '
            '.location-option, '
            '.center-option, '
            '[role="option"], '
            '[role="menuitem"]'
        )

        for opt in options:
            name = opt.inner_text().strip()
            loc_id = (
                opt.get_attribute("data-id")
                or opt.get_attribute("data-location-id")
                or opt.get_attribute("value")
                or name
            )
            if name:
                locations.append({"name": name, "id": loc_id})

        # Close the switcher by pressing Escape
        page.keyboard.press("Escape")
        page.wait_for_timeout(500)
    else:
        # Single location or switcher not found — use current location
        title = page.title()
        locations.append({"name": title, "id": "default"})

    return locations


def _select_location(page: Page, location: dict) -> None:
    """Switch to a specific location in the Playground dashboard."""
    switcher = page.query_selector(
        '[data-testid="location-switcher"], '
        '.location-selector, '
        '.center-selector, '
        '[class*="location" i][class*="switch" i], '
        '[class*="center" i][class*="switch" i]'
    )
    if not switcher:
        return

    switcher.click()
    page.wait_for_timeout(1000)

    # Click the matching location
    options = page.query_selector_all(
        '[data-testid="location-option"], '
        '.location-option, '
        '.center-option, '
        '[role="option"], '
        '[role="menuitem"]'
    )
    for opt in options:
        if opt.inner_text().strip() == location["name"]:
            opt.click()
            page.wait_for_load_state("networkidle")
            page.wait_for_timeout(2000)
            return


def _navigate_to_staff_reports(page: Page) -> None:
    """Navigate to the Staff Payroll / Staff Hours report page."""
    # Try clicking Reports in the sidebar/nav
    reports_link = page.query_selector(
        'a[href*="report"], '
        '[data-testid="reports-nav"], '
        'nav >> text="Reports", '
        'text="Reports"'
    )
    if reports_link:
        reports_link.click()
        page.wait_for_load_state("networkidle")
        page.wait_for_timeout(2000)

    # Look for Staff Payroll or Staff Hours report tile/link
    staff_report = page.query_selector(
        'text="Staff Payroll", '
        'text="Total Staff Hours", '
        'text="Staff Hours", '
        '[data-testid*="staff-payroll"], '
        '[data-testid*="staff-hours"]'
    )
    if staff_report:
        staff_report.click()
        page.wait_for_load_state("networkidle")
        page.wait_for_timeout(2000)


def _set_date_range(page: Page, start_date: date, end_date: date) -> None:
    """Set the report date range."""
    # Look for date input fields
    start_input = page.query_selector(
        'input[name*="start" i], '
        'input[placeholder*="start" i], '
        'input[data-testid*="start-date"]'
    )
    end_input = page.query_selector(
        'input[name*="end" i], '
        'input[placeholder*="end" i], '
        'input[data-testid*="end-date"]'
    )

    if start_input:
        start_input.click(click_count=3)  # Select all existing text
        start_input.fill(start_date.strftime("%m/%d/%Y"))

    if end_input:
        end_input.click(click_count=3)
        end_input.fill(end_date.strftime("%m/%d/%Y"))

    page.wait_for_timeout(500)


def _select_report_type(page: Page, report_type: str = "Total Staff Hours") -> None:
    """Select the report type from the dropdown."""
    dropdown = page.query_selector(
        'select[name*="report" i], '
        '[data-testid*="report-type"], '
        '.report-type-selector'
    )
    if dropdown:
        dropdown.select_option(label=report_type)
        page.wait_for_timeout(500)


def _generate_report(page: Page) -> None:
    """Click the Generate Report button."""
    generate_btn = page.query_selector(
        'button:has-text("Generate Report"), '
        'button:has-text("Generate"), '
        '[data-testid*="generate"]'
    )
    if generate_btn:
        generate_btn.click()
        # Wait for report to generate
        page.wait_for_load_state("networkidle")
        page.wait_for_timeout(5000)


def _download_report(page: Page) -> str | None:
    """Download the generated report as CSV.

    Returns the file path of the downloaded CSV, or None on failure.
    """
    # Count existing files in downloads dir before download
    existing_files = set(glob.glob(os.path.join(config.DOWNLOAD_DIR, "*.csv")))

    # Look for download/export button
    with page.expect_download(timeout=30000) as download_info:
        export_btn = page.query_selector(
            'button:has-text("Download"), '
            'button:has-text("Export"), '
            '[data-testid*="download"], '
            '[data-testid*="export"], '
            'a:has-text("Download"), '
            'a:has-text("Export")'
        )
        if export_btn:
            export_btn.click()

            # If an export modal appears, handle it
            page.wait_for_timeout(1000)
            download_btn = page.query_selector(
                '.modal button:has-text("Download"), '
                '[role="dialog"] button:has-text("Download"), '
                'button:has-text("Export data in all columns")'
            )
            if download_btn:
                download_btn.click()

    download = download_info.value
    dest = os.path.join(config.DOWNLOAD_DIR, download.suggested_filename)
    download.save_as(dest)
    return dest


def fetch_staff_hours(
    start_date: date | None = None,
    end_date: date | None = None,
) -> dict[str, str]:
    """Fetch staff hours reports from Playground for all locations.

    Args:
        start_date: Report start date. Defaults to Jan 1 of current year.
        end_date: Report end date. Defaults to today.

    Returns:
        Dict mapping location name to downloaded CSV file path.
    """
    _ensure_dirs()

    if start_date is None:
        start_date = date(date.today().year, config.PTO_YEAR_START_MONTH, config.PTO_YEAR_START_DAY)
    if end_date is None:
        end_date = date.today()

    if not config.PLAYGROUND_EMAIL or not config.PLAYGROUND_PASSWORD:
        raise ValueError(
            "Playground credentials not set. "
            "Create a .env file with PLAYGROUND_EMAIL and PLAYGROUND_PASSWORD."
        )

    results = {}

    with sync_playwright() as p:
        launch_kwargs = {
            "headless": config.HEADLESS,
            "args": ["--no-sandbox", "--disable-setuid-sandbox"],
        }
        # If the default Playwright browser binary is missing, try to
        # find a compatible one from the cache (handles version mismatches).
        chromium_path = _find_chromium_executable()
        if chromium_path:
            launch_kwargs["executable_path"] = chromium_path

        browser = p.chromium.launch(**launch_kwargs)
        context = browser.new_context(accept_downloads=True)
        page = context.new_page()

        try:
            print("Logging in to Playground...")
            _login(page)

            print("Detecting locations...")
            locations = _get_locations(page)
            print(f"Found {len(locations)} location(s): {[l['name'] for l in locations]}")

            for loc in locations:
                print(f"\nProcessing location: {loc['name']}")
                _select_location(page, loc)
                _navigate_to_staff_reports(page)
                _select_report_type(page, "Total Staff Hours")
                _set_date_range(page, start_date, end_date)
                _generate_report(page)

                csv_path = _download_report(page)
                if csv_path:
                    # Rename file to include location name
                    sanitized_name = loc["name"].replace(" ", "_").replace("/", "-")
                    new_name = f"staff_hours_{sanitized_name}_{start_date}_{end_date}.csv"
                    new_path = os.path.join(config.DOWNLOAD_DIR, new_name)
                    os.rename(csv_path, new_path)
                    results[loc["name"]] = new_path
                    print(f"  Downloaded: {new_path}")
                else:
                    print(f"  WARNING: Failed to download report for {loc['name']}")

        finally:
            browser.close()

    return results
