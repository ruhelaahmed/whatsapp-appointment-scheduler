from apscheduler.schedulers.background import BackgroundScheduler
from datetime import datetime, timedelta
from app.database import SessionLocal
from app import crud
from app.config import REMINDER_OFFSETS
import time as time_module
import logging
from app.utils import combine_date_time
from app import models

logger = logging.getLogger(__name__)

def send_whatsapp_placeholder(phone_number: str, message: str):
    # Placeholder to wire Twilio later. For now we log.
    logger.info("Would send to %s: %s", phone_number, message)

def check_and_send_reminders():
    db = SessionLocal()
    try:
        now = datetime.now()
        for offset_minutes in REMINDER_OFFSETS:
            # target window: appointments starting at now + offset_minutes ± 1 minute
            target = now + timedelta(minutes=offset_minutes)
            date_only = target.date()
            time_only = target.time().replace(second=0, microsecond=0)
            # fetch appointments for that exact minute window +/- 1 min
            appts = db.query(models.Appointment).filter(
                models.Appointment.appointment_date == date_only,
                models.Appointment.appointment_time == time_only,
                models.Appointment.status == models.AppointmentStatus.booked
            ).all()
            for a in appts:
                patient = a.patient
                message = f"Reminder: Your appointment is on {a.appointment_date} at {a.appointment_time}."
                send_whatsapp_placeholder(patient.phone_number, message)
    except Exception:
        logger.exception("reminder job failed")
    finally:
        db.close()

scheduler = BackgroundScheduler()

def start_scheduler():
    # Run every minute to pick up appointments as they approach
    scheduler.add_job(check_and_send_reminders, 'interval', minutes=1, id="reminder_job", replace_existing=True)
    scheduler.start()
