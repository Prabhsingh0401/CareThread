"""Run once to seed realistic demo data into Firestore."""
from google.cloud import firestore
from datetime import datetime, timezone, timedelta
import uuid, os

os.environ["GCP_PROJECT_ID"] = "carethread-prod"
db = firestore.Client()

PATIENT_ID = "demo-patient-001"

# Seed patient profile
db.collection("patients").document(PATIENT_ID).set({
    "name": "Ramesh Kumar",
    "dob": "1947-03-12",
    "age": 78,
    "conditions": ["Hypertension", "Type 2 Diabetes", "Mild Cognitive Impairment"],
    "medications": [
        {"name": "Amlodipine 5mg", "frequency": "Once daily morning"},
        {"name": "Metformin 500mg", "frequency": "Twice daily with meals"},
        {"name": "Aspirin 75mg", "frequency": "Once daily night"},
    ],
    "emergency_contacts": [
        {"name": "Priya Kumar (Daughter)", "phone": "+91-98765-43210", "email": "priya@example.com"},
        {"name": "Arjun Kumar (Son)", "phone": "+91-87654-32109", "email": "arjun@example.com"},
    ],
    "doctor": "Dr. Suresh Mehta — Apollo Hospital",
    "journal_doc_id": "demo-doc-001"
})

def add_event(days_ago, event_type, description, severity, etype="health"):
    ts = datetime.now(timezone.utc) - timedelta(days=days_ago)
    db.collection("patients").document(PATIENT_ID)\
      .collection("events").document(str(uuid.uuid4()))\
      .set({
          "type": etype,
          "event_type": event_type,
          "description": description,
          "severity": severity,
          "ts": ts
      })

# Seed 30 days of realistic events
add_event(0,  "fall",              "Dad fell this morning near the bathroom — no visible injury but shaken", "high")
add_event(1,  "confusion",         "Confused about what day it is, asked for mom twice", "high")
add_event(2,  "missed_medication", "Missed morning Amlodipine dose — forgot after breakfast", "moderate")
add_event(3,  "appointment",       "Cardiology follow-up scheduled — Apollo Hospital, Dr. Mehta", "normal")
add_event(5,  "general",          "Good day overall — walked in garden for 20 mins", "normal")
add_event(6,  "missed_medication", "Missed evening Metformin — was sleeping", "moderate")
add_event(7,  "fall",             "Minor stumble in hallway, caught himself on wall", "high")
add_event(9,  "pain_report",      "Complained of knee pain after walking — rating 4/10", "moderate")
add_event(10, "general",          "Blood pressure reading: 148/92 — slightly elevated", "moderate")
add_event(12, "appointment",      "Neurologist visit completed — MCI stable, review in 3 months", "normal")
add_event(14, "missed_medication","Missed all evening medications — caregiver unavailable", "high")
add_event(15, "confusion",        "Did not recognize nephew for a few minutes, recovered quickly", "high")
add_event(17, "general",          "Good appetite, finished full meals all day", "normal")
add_event(19, "pain_report",      "Chest tightness reported — resolved after rest, ECG normal", "critical")
add_event(21, "general",          "Blood sugar: 187 mg/dL post lunch — higher than target", "moderate")
add_event(23, "missed_medication","Missed morning Aspirin dose", "moderate")
add_event(25, "appointment",      "Diabetologist appointment — HbA1c 7.8, adjusted Metformin dose", "normal")
add_event(27, "general",          "Slept well, mood positive, watched cricket match", "normal")
add_event(29, "fall",             "Fell getting out of bed — bruised elbow, no fracture", "high")
add_event(30, "confusion",        "Forgot he had eaten lunch, asked for food again after 30 mins", "moderate")

# Seed journal entries separately
for i, (days, entry) in enumerate([
    (0, "FALL + CONFUSION\nPatient experienced a fall near bathroom this morning. No visible injury. Confusion episode noted — asked for deceased spouse twice. Pattern: 3rd fall this month. Crisis agent flagged HIGH risk. Neurology appointment expedited."),
    (3, "APPOINTMENT\nCardiology follow-up confirmed for Apr 14 at Apollo Hospital. Reminder set 1 day before and 2 hours before. Family notified via email digest."),
    (7, "FALL — SECOND INCIDENT\nSecond fall this month. Patient caught himself but balance clearly compromised. Physiotherapy referral recommended. Family sync sent to Priya and Arjun."),
]):
    ts = datetime.now(timezone.utc) - timedelta(days=days)
    db.collection("patients").document(PATIENT_ID)\
      .collection("events").document(str(uuid.uuid4()))\
      .set({
          "type": "journal",
          "event_type": "care_note",
          "description": entry[:100],
          "entry": entry,
          "severity": "normal",
          "ts": ts
      })

print(f"Seeded demo data for patient: {PATIENT_ID}")
print("Patient: Ramesh Kumar | 30 days of events | Journal entries | Full profile")
