from google.cloud import firestore
from datetime import datetime, timezone
import uuid

db = firestore.Client()

class CareDB:
    @staticmethod
    def log_event(patient_id: str, event: dict) -> str:
        event_id = str(uuid.uuid4())
        db.collection("patients").document(patient_id)\
          .collection("events").document(event_id)\
          .set({**event, "id": event_id, "ts": datetime.now(timezone.utc)})
        return event_id

    @staticmethod
    def get_recent_events(patient_id: str, days: int = 30) -> list:
        from datetime import timedelta
        cutoff = datetime.now(timezone.utc) - timedelta(days=days)
        return [
            doc.to_dict()
            for doc in db.collection("patients").document(patient_id)
                .collection("events")
                .where("ts", ">=", cutoff)
                .order_by("ts", direction=firestore.Query.DESCENDING)
                .stream()
        ]

    @staticmethod
    def get_patient(patient_id: str) -> dict | None:
        doc = db.collection("patients").document(patient_id).get()
        return doc.to_dict() if doc.exists else None

    @staticmethod
    def upsert_patient(patient_id: str, data: dict):
        db.collection("patients").document(patient_id).set(data, merge=True)
