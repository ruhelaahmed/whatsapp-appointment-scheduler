from datetime import datetime, date, time, timedelta
import pytz
from app.config import TIMEZONE
import json
from typing import List
from pathlib import Path

tz = pytz.timezone(TIMEZONE)

def combine_date_time(d: date, t: time) -> datetime:
    return tz.localize(datetime.combine(d, t))

def load_doctor_schedule(path=None):
    p = Path(path) if path else Path(__file__).parent / "doctor_schedule.json"
    return json.loads(p.read_text())

def is_within_working_hours(appt_date, appt_time, schedule):
    # schedule expects working_hours per weekday like {"mon": ["09:00","17:00"], ...}
    weekday = appt_date.strftime("%a").lower()  # e.g., mon, tue
    weekday_key = weekday[:3]
    wh = schedule.get("working_hours", {}).get(weekday_key)
    if not wh:
        return False
    start = datetime.strptime(wh[0], "%H:%M").time()
    end = datetime.strptime(wh[1], "%H:%M").time()
    return (appt_time >= start) and (appt_time < end)
