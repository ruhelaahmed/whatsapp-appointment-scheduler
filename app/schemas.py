from pydantic import BaseModel, Field
from typing import Optional
from datetime import date, time, datetime

class PatientCreate(BaseModel):
    name: Optional[str]
    phone_number: str
    language_preference: Optional[str] = "en"

class PatientOut(BaseModel):
    id: int
    name: Optional[str]
    phone_number: str
    language_preference: str

    class Config:
        orm_mode = True

class AppointmentCreate(BaseModel):
    phone_number: str
    date: date
    time: time

class AppointmentOut(BaseModel):
    id: int
    patient_id: int
    appointment_date: date
    appointment_time: time
    status: str
    calendar_event_id: Optional[str]
    confirmed: bool

    class Config:
        orm_mode = True

class NLPResult(BaseModel):
    intent: Optional[str]
    date: Optional[str]
    time: Optional[str]
    confidence: Optional[float] = None
    raw: Optional[dict] = None

class UserMessage(BaseModel):
    phone_number: str = Field(..., description="User phone number unique identifier")
    message: str
    language: Optional[str] = "en"
