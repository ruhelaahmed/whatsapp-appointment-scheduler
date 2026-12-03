-- run this if you prefer raw SQL
CREATE TABLE IF NOT EXISTS patients (
  id serial PRIMARY KEY,
  name varchar,
  phone_number varchar UNIQUE NOT NULL,
  language_preference varchar DEFAULT 'en',
  created_at TIMESTAMP DEFAULT now()
);

CREATE TYPE appointment_status AS ENUM ('booked','cancelled','cancelled_late','completed','no_show');

CREATE TABLE IF NOT EXISTS appointments (
  id serial PRIMARY KEY,
  patient_id integer REFERENCES patients(id) ON DELETE CASCADE,
  appointment_date date NOT NULL,
  appointment_time time NOT NULL,
  status appointment_status DEFAULT 'booked',
  calendar_event_id varchar,
  confirmed boolean DEFAULT false,
  created_at TIMESTAMP DEFAULT now(),
  updated_at TIMESTAMP
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_date_time ON appointments (appointment_date, appointment_time);
