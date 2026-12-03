import os
from dotenv import load_dotenv
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/appointments_db")
TIMEZONE = os.getenv("TIMEZONE", "Asia/Dubai")
REMINDER_OFFSETS = [24*60, 3*60]  # minutes: 24h and 3h
CANCELLATION_LOCK_MINUTES = int(os.getenv("CANCELLATION_LOCK_MINUTES", "360"))  # 6 hours => 360 minutes

# Google Calendar credentials
GOOGLE_CREDENTIALS_PATH = os.getenv("GOOGLE_CREDENTIALS_PATH")
GOOGLE_TOKEN_PATH = os.getenv("GOOGLE_TOKEN_PATH")
