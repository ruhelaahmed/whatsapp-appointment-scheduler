from app.gpt_service import extract_nlp
from app import crud, calendar_service, utils
from datetime import datetime, timedelta
from fastapi import HTTPException
from app.config import CANCELLATION_LOCK_MINUTES
from sqlalchemy.orm import Session
import dateutil.parser
import pytz
import re


from datetime import datetime, timedelta
import dateutil.parser
import re

def parse_date_time(parsed_nlp, reference_tz=None):
    """
    Convert parsed_nlp["date"] and ["time"] into Python date/time.
    Supports natural phrases like 'tomorrow', 'next Monday', 'in 2 days'.
    """
    d = parsed_nlp.get("date")
    t = parsed_nlp.get("time")
    parsed_date = None
    parsed_time = None

    now = datetime.now()

    # --- Handle relative or natural language dates ---
    if d:
        lower_d = d.lower().strip()
        try:
            if lower_d in ["today"]:
                parsed_date = now.date()
            elif lower_d in ["tomorrow"]:
                parsed_date = (now + timedelta(days=1)).date()
            elif "day after" in lower_d:
                parsed_date = (now + timedelta(days=2)).date()
            elif re.match(r"in (\d+) days", lower_d):
                days = int(re.findall(r"\d+", lower_d)[0])
                parsed_date = (now + timedelta(days=days)).date()
            elif "next monday" in lower_d:
                parsed_date = (now + timedelta((0 - now.weekday() + 7) % 7)).date()
            elif "next tuesday" in lower_d:
                parsed_date = (now + timedelta((1 - now.weekday() + 7) % 7)).date()
            elif "next wednesday" in lower_d:
                parsed_date = (now + timedelta((2 - now.weekday() + 7) % 7)).date()
            elif "next thursday" in lower_d:
                parsed_date = (now + timedelta((3 - now.weekday() + 7) % 7)).date()
            elif "next friday" in lower_d:
                parsed_date = (now + timedelta((4 - now.weekday() + 7) % 7)).date()
            elif "next saturday" in lower_d:
                parsed_date = (now + timedelta((5 - now.weekday() + 7) % 7)).date()
            elif "next sunday" in lower_d:
                parsed_date = (now + timedelta((6 - now.weekday() + 7) % 7)).date()
            else:
                # try generic parsing for "2025-11-05", etc.
                parsed_dt = dateutil.parser.parse(d, fuzzy=True, default=now)
                parsed_date = parsed_dt.date()
        except Exception:
            parsed_date = None

    # --- Parse time normally ---
    if t:
        try:
            parsed_dt = dateutil.parser.parse(t, fuzzy=True, default=now)
            parsed_time = parsed_dt.time()
        except Exception:
            parsed_time = None

    return parsed_date, parsed_time



def handle_message(db: Session, phone_number: str, message: str, language: str = "en"):
    """
    Handles natural-language user messages.
    Returns { reply: "...", nlp: {...}, ... } to FastAPI endpoint.
    """
    nlp = extract_nlp(message, language)
    intent = nlp.get("intent", "unknown")

    if intent not in ("book", "cancel", "reschedule", "info", "confirm"):
        intent = "unknown"

    # --- INFO intent --------------------------------------------------------
    if intent == "info":
        if "working hours" in message.lower() or "hours" in message.lower():
            schedule = utils.load_doctor_schedule()
            wh = schedule.get("working_hours", {})
            return {"reply": f"Clinic working hours: {wh}", "nlp": nlp}

        next_appt = crud.get_next_appointment_for_patient(db, phone_number)
        if not next_appt:
            return {"reply": "You have no upcoming appointments.", "nlp": nlp}
        return {
            "reply": f"Your next appointment is on {next_appt.appointment_date} at {next_appt.appointment_time}.",
            "nlp": nlp,
        }

    # --- BOOK intent --------------------------------------------------------
    if intent == "book":
        parsed_date, parsed_time = parse_date_time(nlp)
        if not parsed_date or not parsed_time:
            return {
                "reply": "I couldn’t understand the date/time — please send like ‘tomorrow at 10 am’ or ‘2025-11-05 14:30’.",
                "nlp": nlp,
            }

        schedule = utils.load_doctor_schedule()
        if not utils.is_within_working_hours(parsed_date, parsed_time, schedule):
            return {
                "reply": "Requested time is outside working hours. Please pick another time.",
                "nlp": nlp,
            }

        # Combine into aware datetimes
        tz = pytz.timezone(utils.TIMEZONE) if hasattr(utils, "TIMEZONE") else pytz.UTC
        start_dt = utils.combine_date_time(parsed_date, parsed_time)
        end_dt = start_dt + timedelta(minutes=30)

        # Check availability in Google Calendar
        if not calendar_service.safe_check_slot_available(start_dt, end_dt):
            # suggest next two free 30-min slots
            alternatives = []
            dt = start_dt
            for i in range(1, 6):
                candidate = dt + timedelta(minutes=30 * i)
                if utils.is_within_working_hours(candidate.date(), candidate.time(), schedule):
                    if calendar_service.safe_check_slot_available(
                        candidate, candidate + timedelta(minutes=30)
                    ):
                        alternatives.append(
                            f"{candidate.date()} {candidate.strftime('%H:%M')}"
                        )
                if len(alternatives) >= 2:
                    break
            alt_text = ", ".join(alternatives) if alternatives else "no nearby free slots"
            return {
                "reply": f"That slot isn’t available. Next options: {alt_text}",
                "nlp": nlp,
            }

        # Create patient + appointment
        patient = crud.get_or_create_patient(db, phone_number, name=None, language=language)

        # Create Google Calendar event
        event_id = calendar_service.safe_create_event(
            "Doctor Appointment", start_dt, end_dt, patient_name=patient.name or phone_number
        )
        if not event_id:
            return {"reply": "Calendar sync failed. Please try again.", "nlp": nlp}

        try:
            appt = crud.create_appointment(
                db, patient.id, parsed_date, parsed_time, calendar_event_id=event_id
            )
        except HTTPException as e:
            # remove the event if booking failed
            calendar_service.safe_delete_event(event_id)
            return {"reply": f"Could not book: {e.detail}", "nlp": nlp}

        return {
            "reply": f"✅ Appointment confirmed for {parsed_date} at {parsed_time.strftime('%H:%M')}.",
            "nlp": nlp,
            "appointment_id": appt.id,
        }

    # --- CANCEL intent ------------------------------------------------------
    if intent == "cancel":
        appt = crud.get_next_appointment_for_patient(db, phone_number)
        if not appt:
            return {"reply": "You have no upcoming appointments to cancel.", "nlp": nlp}

        dt_appt = datetime.combine(appt.appointment_date, appt.appointment_time)
        minutes_until = (dt_appt - datetime.now()).total_seconds() / 60
        late = minutes_until < CANCELLATION_LOCK_MINUTES

        # ask for confirmation if user hasn't explicitly confirmed
        if not nlp.get("confirm", False):
            return {
                "reply": f"This appointment is {'less than 6 hours away' if late else 'more than 6 hours away'}. Reply ‘Yes’ to confirm cancellation.",
                "nlp": nlp,
                "need_confirm": True,
            }

        calendar_service.safe_delete_event(appt.calendar_event_id)
        appt = crud.cancel_appointment(db, appt, late=late)
        return {
            "reply": f"Appointment on {appt.appointment_date} at {appt.appointment_time} has been cancelled.",
            "nlp": nlp,
        }

    # --- RESCHEDULE intent --------------------------------------------------
    if intent == "reschedule":
        appt = crud.get_next_appointment_for_patient(db, phone_number)
        if not appt:
            return {"reply": "No existing appointment to reschedule.", "nlp": nlp}

        parsed_date, parsed_time = parse_date_time(nlp)
        if not parsed_date or not parsed_time:
            return {
                "reply": "Please provide the new date/time you’d like (e.g. ‘next Friday at 11 am’).",
                "nlp": nlp,
            }

        schedule = utils.load_doctor_schedule()
        if not utils.is_within_working_hours(parsed_date, parsed_time, schedule):
            return {"reply": "Requested new time is outside working hours.", "nlp": nlp}

        start_dt = utils.combine_date_time(parsed_date, parsed_time)
        end_dt = start_dt + timedelta(minutes=30)

        if not calendar_service.safe_check_slot_available(start_dt, end_dt):
            return {"reply": "That new slot is unavailable. Please choose another.", "nlp": nlp}

        # Create new calendar event first
        new_event_id = calendar_service.safe_create_event(
            "Doctor Appointment (Rescheduled)", start_dt, end_dt, None
        )
        if not new_event_id:
            return {"reply": "Calendar error during reschedule.", "nlp": nlp}

        try:
            updated = crud.update_appointment(
                db, appt, parsed_date, parsed_time, calendar_event_id=new_event_id
            )
            # delete old event
            calendar_service.safe_delete_event(appt.calendar_event_id)
        except HTTPException as e:
            calendar_service.safe_delete_event(new_event_id)
            return {"reply": f"Reschedule failed: {e.detail}", "nlp": nlp}

        return {
            "reply": f"✅ Appointment rescheduled to {parsed_date} at {parsed_time.strftime('%H:%M')}.",
            "nlp": nlp,
        }

    # --- fallback -----------------------------------------------------------
    return {
        "reply": "Sorry, I didn’t understand. You can say: book, cancel, reschedule, or ask for working hours.",
        "nlp": nlp,
    }
