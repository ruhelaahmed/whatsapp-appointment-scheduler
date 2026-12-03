from fastapi import FastAPI, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from database import engine, Base, get_db
from app import models
from app import logic_router, scheduler
from pydantic import BaseModel
from app.schemas import UserMessage, AppointmentCreate, AppointmentOut, PatientCreate, PatientOut
from sqlalchemy.orm import Session
import uvicorn
import logging
from app.config import TIMEZONE

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# create DB tables if they don't exist (simple approach)
Base.metadata.create_all(bind=engine)

app = FastAPI(title="WhatsApp Appointment Bot - Single Doctor (FastAPI)", version="1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.on_event("startup")
def startup_event():
    logger.info("Starting scheduler...")
    scheduler.start_scheduler()
    logger.info("Scheduler started.")

@app.post("/message")
def receive_message(payload: UserMessage, db: Session = Depends(get_db)):
    """
    Receive a message (simulate WhatsApp inbound message)
    payload:
    {
        "phone_number": "+923001234567",
        "message": "I want an appointment tomorrow at 10am",
        "language": "en"
    }
    """
    result = logic_router.handle_message(db, payload.phone_number, payload.message, payload.language)
    return result

@app.get("/appointments/next")
def get_next(phone_number: str, db: Session = Depends(get_db)):
    appt = logic_router.crud.get_next_appointment_for_patient(db, phone_number)
    if not appt:
        raise HTTPException(status_code=404, detail="No upcoming appointment")
    return {
        "appointment_date": appt.appointment_date,
        "appointment_time": appt.appointment_time,
        "status": appt.status.value
    }

@app.post("/appointments/create", response_model=AppointmentOut)
def create_appointment_endpoint(payload: AppointmentCreate, db: Session = Depends(get_db)):
    patient = logic_router.crud.get_or_create_patient(db, payload.phone_number)
    # naive create + calendar stub
    from app.utils import combine_date_time
    from datetime import timedelta
    start_dt = combine_date_time(payload.date, payload.time)
    end_dt = start_dt + timedelta(minutes=30)
    from app.calendar_service import create_event_stub
    event_id = create_event_stub("Doctor Appointment", start_dt, end_dt, patient.name or payload.phone_number)
    appt = logic_router.crud.create_appointment(db, patient.id, payload.date, payload.time, calendar_event_id=event_id)
    return appt

@app.post("/appointments/cancel")
def cancel_endpoint(phone_number: str, db: Session = Depends(get_db)):
    appt = logic_router.crud.get_next_appointment_for_patient(db, phone_number)
    if not appt:
        raise HTTPException(status_code=404, detail="No upcoming appointment")
    from datetime import datetime
    dt_appt = datetime.combine(appt.appointment_date, appt.appointment_time)
    minutes_until = (dt_appt - datetime.now()).total_seconds() / 60
    late = minutes_until < 360
    # cancel
    from app.calendar_service import delete_event_stub
    delete_event_stub(appt.calendar_event_id)
    appt = logic_router.crud.cancel_appointment(db, appt, late=late)
    return {"detail": "cancelled", "status": appt.status.value}

if __name__ == "__main__":
    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=True)






























# from openai import OpenAI
# import os

# # --- Setup ---
# os.environ["OPENAI_API_KEY"] = "YOUR_OPENAI_API_KEY"
# client = OpenAI()

# print("Chat started! Type 'exit' to quit.\n")

# # --- Chat Loop ---
# messages = [{"role": "system", "content": "You are a friendly AI assistant."}]

# while True:
#     user_input = input("You: ").strip()
#     if user_input.lower() in ["exit", "quit"]:
#         print("Goodbye!")
#         break

#     messages.append({"role": "user", "content": user_input})

#     try:
#         response = client.chat.completions.create(
#             model="o3-mini-2025-01-31",
#             messages=messages
#         )
#         reply = response.choices[0].message.content
#         print("AI:", reply, "\n")

#         messages.append({"role": "assistant", "content": reply})
#     except Exception as e:
#         print("Error:", e)
#         break
