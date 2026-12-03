import os
import logging
import json
from datetime import datetime, timedelta
from typing import Optional, List, Dict
from pathlib import Path
import time

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

from app.config import GOOGLE_CREDENTIALS_PATH, GOOGLE_TOKEN_PATH, TIMEZONE

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

# Calendar API scope for read/write access
SCOPES = ["https://www.googleapis.com/auth/calendar"]

# Use env vars or config values. GOOGLE_CREDENTIALS_PATH should point to your client_secret *.json
# GOOGLE_TOKEN_PATH is where the user's token (refresh + access tokens) will be saved (e.g., token.json)
CREDS_PATH = GOOGLE_CREDENTIALS_PATH or os.getenv("GOOGLE_CREDENTIALS_PATH", "credentials.json")
TOKEN_PATH = GOOGLE_TOKEN_PATH or os.getenv("GOOGLE_TOKEN_PATH", "token.json")
APP_CALENDAR_ID = os.getenv("GOOGLE_CALENDAR_ID", "primary")  # default to primary calendar

# A small helper to convert to RFC3339 timestamps with timezone info
def _to_rfc3339(dt: datetime) -> str:
    # dt should be timezone-aware or in local timezone — google accepts RFC3339 naive timestamps too but it's better to include timezone offset
    # We'll format as ISO with 'Z' only for UTC; if tzinfo present, isoformat() will include offset.
    if dt.tzinfo:
        return dt.isoformat()
    # If naive, assume local timezone (user provided) — append :00 offset by TIMEZONE not handled here. Best if you provide aware datetimes.
    return dt.isoformat()

def ensure_credentials(force_local_flow: bool = False) -> Credentials:
    """
    Ensure we have valid credentials. If token file is missing or expired and no refresh token, run local flow.
    Returns google.oauth2.credentials.Credentials object.
    """
    creds: Optional[Credentials] = None
    creds_path = Path(TOKEN_PATH)
    client_path = Path(CREDS_PATH)

    if not client_path.exists():
        raise FileNotFoundError(f"Google client credentials not found at {CREDS_PATH}. Please download from GCP and set GOOGLE_CREDENTIALS_PATH.")

    # If token exists, try to load it
    if creds_path.exists() and not force_local_flow:
        try:
            creds_data = json.loads(creds_path.read_text())
            creds = Credentials.from_authorized_user_info(info=creds_data, scopes=SCOPES)
        except Exception:
            logger.exception("Failed to load token file - will attempt local flow to reauthorize.")
            creds = None

    # If no valid creds or creds expired without refresh token, run local flow
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            try:
                logger.info("Refreshing Google credentials using refresh token...")
                creds.refresh(Request())
                # Save refreshed token
                with open(TOKEN_PATH, "w") as f:
                    f.write(creds.to_json())
                logger.info("Credentials refreshed and saved to %s", TOKEN_PATH)
                return creds
            except Exception:
                logger.exception("Failed to refresh token; will run local flow.")
        # Local interactive flow (opens browser)
        logger.info("Running OAuth local flow to acquire Google credentials. This will open a browser window.")
        flow = InstalledAppFlow.from_client_secrets_file(str(client_path), SCOPES)
        creds = flow.run_local_server(port=0)
        # Save to token file
        with open(TOKEN_PATH, "w") as token_file:
            token_file.write(creds.to_json())
        logger.info("Saved new token to %s", TOKEN_PATH)

    return creds

def get_service():
    """
    Returns an authenticated Google Calendar service instance. Ensures credentials are valid.
    """
    creds = ensure_credentials()
    try:
        service = build("calendar", "v3", credentials=creds, cache_discovery=False)
        return service
    except Exception as e:
        logger.exception("Failed to build Google Calendar service: %s", e)
        raise

def check_slot_available(start_dt: datetime, end_dt: datetime, calendar_id: str = APP_CALENDAR_ID, buffer_minutes: int = 0) -> bool:
    """
    Query the Calendar freeBusy API to check if the given slot is free.
    start_dt, end_dt should be aware datetimes (preferred) or naive datetimes (assumed to be local).
    buffer_minutes: optional time added before and after (to check buffer zone)
    Returns True if free, False if busy or error (be defensive).
    """
    service = get_service()
    # adjust buffer
    if buffer_minutes:
        start_dt = start_dt - timedelta(minutes=buffer_minutes)
        end_dt = end_dt + timedelta(minutes=buffer_minutes)

    body = {
        "timeMin": _to_rfc3339(start_dt),
        "timeMax": _to_rfc3339(end_dt),
        "items": [{"id": calendar_id}],
    }
    try:
        fb = service.freebusy().query(body=body).execute()
        cal_busy = fb.get("calendars", {}).get(calendar_id, {}).get("busy", [])
        is_free = len(cal_busy) == 0
        logger.debug("Freebusy query returned %s busy intervals", len(cal_busy))
        return is_free
    except HttpError as e:
        logger.exception("Google Calendar freebusy query failed: %s", str(e))
        # if API fails, be conservative: return False (not available) or True? We'll return False to avoid overbooking.
        return False
    except Exception:
        logger.exception("Unexpected error during freebusy query")
        return False

def create_event(summary: str,
                 start_dt: datetime,
                 end_dt: datetime,
                 patient_name: Optional[str] = None,
                 description: Optional[str] = None,
                 attendees: Optional[List[Dict[str, str]]] = None,
                 calendar_id: str = APP_CALENDAR_ID,
                 reminders: Optional[List[Dict]] = None,
                 timezone: Optional[str] = None) -> str:
    """
    Create a Google Calendar event and return event ID.
    - start_dt and end_dt should be datetime objects (preferably timezone-aware).
    - attendees: list of dicts e.g., [{"email": "patient@example.com", "displayName": "John"}]
    - reminders: follow Google event reminders format; example:
        {"useDefault": False, "overrides": [{"method": "popup", "minutes": 60}]}
    """
    service = get_service()
    body = {
        "summary": summary,
        "description": description or (f"Appointment for {patient_name}" if patient_name else None),
        "start": {"dateTime": _to_rfc3339(start_dt), "timeZone": timezone or TIMEZONE},
        "end": {"dateTime": _to_rfc3339(end_dt), "timeZone": timezone or TIMEZONE},
        "attendees": attendees or [],
        "reminders": reminders or {"useDefault": True},
    }
    # Remove keys with None values
    body = {k: v for k, v in body.items() if v is not None}
    try:
        event = service.events().insert(calendarId=calendar_id, body=body, sendUpdates="none").execute()
        event_id = event.get("id")
        logger.info("Created event %s for %s -> %s", event_id, patient_name, start_dt)
        return event_id
    except HttpError as e:
        logger.exception("Failed to create calendar event: %s", str(e))
        raise
    except Exception:
        logger.exception("Unexpected error creating event")
        raise

def delete_event(event_id: str, calendar_id: str = APP_CALENDAR_ID) -> bool:
    """
    Delete event by event_id. Returns True on success, False otherwise.
    """
    service = get_service()
    try:
        service.events().delete(calendarId=calendar_id, eventId=event_id, sendUpdates="none").execute()
        logger.info("Deleted event %s", event_id)
        return True
    except HttpError as e:
        # 404 means not found — consider as success (already deleted)
        if e.resp.status == 404:
            logger.warning("Event %s not found (404).", event_id)
            return True
        logger.exception("Failed to delete event %s: %s", event_id, str(e))
        return False
    except Exception:
        logger.exception("Unexpected error deleting event %s", event_id)
        return False

# Lightweight helper: safe version used by the rest of the app (returns stub-like values on failure)
def safe_check_slot_available(start_dt: datetime, end_dt: datetime, calendar_id: str = APP_CALENDAR_ID, buffer_minutes: int = 0) -> bool:
    try:
        return check_slot_available(start_dt, end_dt, calendar_id, buffer_minutes)
    except Exception:
        logger.exception("safe_check_slot_available failed — returning False to avoid booking conflicts.")
        return False

def safe_create_event(summary: str, start_dt: datetime, end_dt: datetime, patient_name: Optional[str] = None, **kwargs) -> Optional[str]:
    try:
        return create_event(summary, start_dt, end_dt, patient_name, **kwargs)
    except Exception:
        logger.exception("safe_create_event failed — returning None")
        return None

def safe_delete_event(event_id: str) -> bool:
    try:
        return delete_event(event_id)
    except Exception:
        logger.exception("safe_delete_event failed")
        return False
