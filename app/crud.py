from sqlalchemy.orm import Session
from app import models, schemas
from datetime import datetime, date, time as dtime
from sqlalchemy.exc import IntegrityError
from fastapi import HTTPException
from typing import Optional, List

def get_or_create_patient(db: Session, phone_number: str, name: Optional[str] = None, language: str = "en"):
    patient = db.query(models.Patient).filter(models.Patient.phone_number == phone_number).first()
    if patient:
        return patient
    patient = models.Patient(name=name, phone_number=phone_number, language_preference=language)
    db.add(patient)
    db.commit()
    db.refresh(patient)
    return patient

def get_next_appointment_for_patient(db: Session, phone_number: str):
    patient = db.query(models.Patient).filter(models.Patient.phone_number == phone_number).first()
    if not patient:
        return None
    appt = db.query(models.Appointment).filter(
        models.Appointment.patient_id == patient.id,
        models.Appointment.status == models.AppointmentStatus.booked
    ).order_by(models.Appointment.appointment_date, models.Appointment.appointment_time).first()
    return appt

def create_appointment(db: Session, patient_id: int, appt_date: date, appt_time: dtime, calendar_event_id: Optional[str] = None):
    appt = models.Appointment(
        patient_id=patient_id,
        appointment_date=appt_date,
        appointment_time=appt_time,
        status=models.AppointmentStatus.booked,
        calendar_event_id=calendar_event_id
    )
    db.add(appt)
    try:
        db.commit()
    except IntegrityError as e:
        db.rollback()
        raise HTTPException(status_code=400, detail="Time slot already taken")
    db.refresh(appt)
    return appt

def cancel_appointment(db: Session, appointment: models.Appointment, late: bool = False):
    if late:
        appointment.status = models.AppointmentStatus.cancelled_late
    else:
        appointment.status = models.AppointmentStatus.cancelled
    db.add(appointment)
    db.commit()
    db.refresh(appointment)
    return appointment

def find_appointment_by_id(db: Session, appointment_id: int):
    return db.query(models.Appointment).filter(models.Appointment.id == appointment_id).first()

def find_appointments_between(db: Session, start_date, end_date) -> List[models.Appointment]:
    return db.query(models.Appointment).filter(models.Appointment.appointment_date >= start_date, models.Appointment.appointment_date <= end_date).all()

def update_appointment(db: Session, appointment: models.Appointment, new_date, new_time, calendar_event_id=None):
    appointment.appointment_date = new_date
    appointment.appointment_time = new_time
    if calendar_event_id is not None:
        appointment.calendar_event_id = calendar_event_id
    db.add(appointment)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=400, detail="Requested new time conflicts with existing booking")
    db.refresh(appointment)
    return appointment
