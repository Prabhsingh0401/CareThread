from google.adk.agents import Agent
from google.adk.tools import FunctionTool
from googleapiclient.discovery import build
from google.oauth2.credentials import Credentials
from core.firestore import CareDB
from datetime import datetime, timezone

def log_health_event(patient_id: str, event_type: str, description: str,
                     severity: str = "normal", vitals: dict = None) -> dict:
    """Log a health event and check for anomaly patterns."""
    event = {
        "type": "health",
        "event_type": event_type,
        "description": description,
        "severity": severity,
        "vitals": vitals or {},
    }
    event_id = CareDB.log_event(patient_id, event)

    # Check for concerning patterns (3+ similar events in 30 days)
    recent = CareDB.get_recent_events(patient_id, days=30)
    similar = [e for e in recent if e.get("event_type") == event_type]

    alert = None
    if len(similar) >= 3:
        alert = {
            "type": "pattern_alert",
            "message": f"Detected {len(similar)} '{event_type}' events in 30 days",
            "events": similar[:5]
        }

    return {"event_id": event_id, "logged": True, "alert": alert}

def get_health_summary(patient_id: str, days: int = 7) -> dict:
    """Retrieve and summarize recent health events."""
    events = CareDB.get_recent_events(patient_id, days=days)
    health_events = [e for e in events if e.get("type") == "health"]
    
    concerns = [e for e in health_events if e.get("severity") in ("high", "critical")]
    
    return {
        "total_events": len(health_events),
        "concerns": concerns,
        "summary": f"{len(health_events)} health events in last {days} days, {len(concerns)} concerns"
    }

health_agent = Agent(
    name="health_agent",
    model="gemini-2.0-flash",
    description="Tracks vitals, medications, symptoms. Flags anomalies and patterns.",
    instruction="""You are a health monitoring agent for family caregivers.
    Log all health events accurately. Always check for patterns.
    Flag anything involving falls, confusion, chest pain, or breathing difficulties as high severity.
    For medication misses: track frequency — 2+ in a week warrants a pattern alert.""",
    tools=[
        FunctionTool(log_health_event),
        FunctionTool(get_health_summary),
    ]
)
