from google.adk.agents import Agent
from google.adk.tools import FunctionTool
from googleapiclient.discovery import build
from google.oauth2.credentials import Credentials
from datetime import datetime, timedelta
import os

def get_upcoming_appointments(credentials_dict: dict, days: int = 14) -> list:
    """Fetch upcoming appointments from Google Calendar."""
    creds = Credentials(**credentials_dict)
    service = build("calendar", "v3", credentials=creds)
    
    now = datetime.utcnow().isoformat() + "Z"
    end = (datetime.utcnow() + timedelta(days=days)).isoformat() + "Z"
    
    result = service.events().list(
        calendarId="primary", timeMin=now, timeMax=end,
        maxResults=20, singleEvents=True, orderBy="startTime"
    ).execute()
    
    return [
        {
            "id": e["id"],
            "title": e.get("summary", ""),
            "start": e["start"].get("dateTime", e["start"].get("date")),
            "location": e.get("location", ""),
            "description": e.get("description", "")
        }
        for e in result.get("items", [])
    ]

def reschedule_appointment(credentials_dict: dict, event_id: str,
                           new_datetime: str, reason: str) -> dict:
    """Reschedule a calendar event."""
    creds = Credentials(**credentials_dict)
    service = build("calendar", "v3", credentials=creds)
    
    event = service.events().get(calendarId="primary", eventId=event_id).execute()
    
    # Parse and update time
    from dateutil import parser
    new_dt = parser.parse(new_datetime)
    duration = timedelta(hours=1)
    
    event["start"] = {"dateTime": new_dt.isoformat()}
    event["end"] = {"dateTime": (new_dt + duration).isoformat()}
    event["description"] = f"{event.get('description', '')}\n\nRescheduled: {reason}"
    
    updated = service.events().update(
        calendarId="primary", eventId=event_id, body=event
    ).execute()
    
    return {"success": True, "event_id": event_id, "new_time": new_datetime}

def create_reminder(credentials_dict: dict, title: str, datetime_str: str,
                    notes: str = "") -> dict:
    """Create a reminder event in Google Calendar."""
    creds = Credentials(**credentials_dict)
    service = build("calendar", "v3", credentials=creds)
    
    from dateutil import parser
    dt = parser.parse(datetime_str)
    
    event = {
        "summary": f"[CareThread] {title}",
        "description": notes,
        "start": {"dateTime": dt.isoformat(), "timeZone": "America/New_York"},
        "end": {"dateTime": (dt + timedelta(minutes=30)).isoformat(), "timeZone": "America/New_York"},
        "reminders": {"useDefault": False, "overrides": [
            {"method": "email", "minutes": 60},
            {"method": "popup", "minutes": 15}
        ]}
    }
    
    created = service.events().insert(calendarId="primary", body=event).execute()
    return {"event_id": created["id"], "link": created.get("htmlLink")}

schedule_agent = Agent(
    name="schedule_agent",
    model="gemini-2.0-flash",
    description="Manages appointments, creates reminders, resolves scheduling conflicts.",
    instruction="""You manage medical appointments for caregivers.
    When new symptoms are reported, check if any upcoming appointment can be moved sooner.
    Always create follow-up reminders after appointments.
    Flag conflicts proactively.""",
    tools=[
        FunctionTool(get_upcoming_appointments),
        FunctionTool(reschedule_appointment),
        FunctionTool(create_reminder),
    ]
)
