"""Configuration for the Staff PTO Calculator."""

import os
from dotenv import load_dotenv

load_dotenv()

# Playground credentials
PLAYGROUND_EMAIL = os.getenv("PLAYGROUND_EMAIL", "")
PLAYGROUND_PASSWORD = os.getenv("PLAYGROUND_PASSWORD", "")

# Playground URLs
PLAYGROUND_LOGIN_URL = "https://app.tryplayground.com/signin"
PLAYGROUND_BASE_URL = "https://app.tryplayground.com"

# PTO policy
PTO_ACCRUAL_RATE = 1 / 30  # 1 hour PTO per 30 hours worked
PTO_ANNUAL_CAP = 40  # Maximum PTO hours per year
PTO_YEAR_START_MONTH = 1  # January (calendar year)
PTO_YEAR_START_DAY = 1

# Browser automation
DOWNLOAD_DIR = os.path.join(os.path.dirname(__file__), "downloads")
OUTPUT_DIR = os.path.join(os.path.dirname(__file__), "output")
HEADLESS = True  # Run browser in headless mode
