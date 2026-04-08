from google.adk.agents import Agent
from google.adk.tools import FunctionTool
from googleapiclient.discovery import build
from google.oauth2.credentials import Credentials
from core.firestore import CareDB
from datetime import datetime, timezone

def append_to_care_journal(credentials_dict: dict, patient_id: str,
                            doc_id: str, entry: str, event_type: str) -> dict:
    """Append a timestamped entry to the patient's Google Doc care journal."""
    creds = Credentials(**credentials_dict)
    service = build("docs", "v1", credentials=creds)
    
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    formatted = f"\n{ts} — {event_type.upper()}\n{entry}\n{'—'*40}\n"
    
    requests = [{
        "insertText": {
            "location": {"index": 1},
            "text": formatted
        }
    }]
    
    service.documents().batchUpdate(
        documentId=doc_id,
        body={"requests": requests}
    ).execute()
    
    # Mirror to Firestore for querying
    CareDB.log_event(patient_id, {
        "type": "journal",
        "event_type": event_type,
        "entry": entry,
        "doc_id": doc_id
    })
    
    return {"appended": True, "timestamp": ts}

def create_care_journal(credentials_dict: dict, patient_name: str) -> dict:
    """Create a new Google Doc care journal for a patient."""
    creds = Credentials(**credentials_dict)
    service = build("docs", "v1", credentials=creds)
    
    doc = service.documents().create(body={
        "title": f"CareThread Journal — {patient_name}"
    }).execute()
    
    doc_id = doc["documentId"]
    header = f"CARETHREAD CARE JOURNAL\nPatient: {patient_name}\nStarted: {datetime.now(timezone.utc).strftime('%Y-%m-%d')}\n{'='*50}\n\n"
    
    service.documents().batchUpdate(
        documentId=doc_id,
        body={"requests": [{"insertText": {"location": {"index": 1}, "text": header}}]}
    ).execute()
    
    return {"doc_id": doc_id, "url": f"https://docs.google.com/document/d/{doc_id}"}

journal_agent = Agent(
    name="journal_agent",
    model="gemini-2.0-flash",
    description="Auto-documents care events to Google Docs and Firestore.",
    instruction="""You maintain a longitudinal care journal.
    Write entries clearly and concisely — date, event, context, action taken.
    Build a chronological record that a doctor could review.
    Tag entries by type: medication, fall, symptom, appointment, crisis, routine.""",
    tools=[
        FunctionTool(append_to_care_journal),
        FunctionTool(create_care_journal),
    ]
)
