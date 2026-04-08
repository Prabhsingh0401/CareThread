from google.adk.agents import Agent
from google.adk.tools import FunctionTool
from core.firestore import CareDB
from googleapiclient.discovery import build
from google.oauth2.credentials import Credentials
import base64
from email.mime.text import MIMEText

def scan_for_crisis_patterns(patient_id: str) -> dict:
    events = CareDB.get_recent_events(patient_id, days=30)
    
    falls = [e for e in events if "fall" in e.get("description", "").lower()]
    confusion = [e for e in events if "confus" in e.get("description", "").lower()]
    high_severity = [e for e in events if e.get("severity") in ("high", "critical")]
    missed_meds = [e for e in events if e.get("event_type") == "missed_medication"]
    
    risk_score = (len(falls) * 3) + (len(confusion) * 2) + len(high_severity) + len(missed_meds)
    risk_level = "critical" if risk_score >= 8 else "high" if risk_score >= 4 else "moderate" if risk_score >= 2 else "low"
    
    patterns = []
    if len(falls) >= 2: patterns.append(f"{len(falls)} falls in 30 days")
    if len(confusion) >= 2: patterns.append(f"Repeated confusion episodes ({len(confusion)})")
    if len(missed_meds) >= 4: patterns.append(f"Frequent missed medications ({len(missed_meds)})")
    
    return {
        "risk_level": risk_level,
        "risk_score": risk_score,
        "patterns": patterns,
        "event_counts": {
            "falls": len(falls),
            "confusion": len(confusion),
            "high_severity": len(high_severity),
            "missed_meds": len(missed_meds)
        },
        "clinical_summary": f"Patient shows {risk_level} risk. " + "; ".join(patterns) if patterns else "No critical patterns detected."
    }

def send_crisis_email_alert(credentials_dict: dict, to_emails: list,
                             patient_name: str, message: str, risk_level: str) -> dict:
    """Send urgent crisis alert via Gmail instead of SMS."""
    creds = Credentials(**credentials_dict)
    service = build("gmail", "v1", credentials=creds)
    
    urgency_emoji = {"critical": "🚨", "high": "⚠️", "moderate": "📋"}.get(risk_level, "📋")
    
    html_body = f"""
    <div style="font-family: monospace; max-width: 600px; border-left: 4px solid #E24B4A; padding-left: 16px;">
      <h2 style="color: #E24B4A;">{urgency_emoji} CareThread Crisis Alert — {risk_level.upper()}</h2>
      <p><strong>Patient:</strong> {patient_name}</p>
      <p><strong>Alert:</strong> {message}</p>
      <p style="color: #888; font-size: 12px;">Sent by CareThread — multi-agent care coordinator</p>
    </div>
    """
    
    results = []
    for email in to_emails:
        msg = MIMEText(html_body, "html")
        msg["to"] = email
        msg["subject"] = f"{urgency_emoji} [CareThread CRISIS] {patient_name} — {risk_level.upper()} risk detected"
        encoded = base64.urlsafe_b64encode(msg.as_bytes()).decode()
        service.users().messages().send(userId="me", body={"raw": encoded}).execute()
        results.append(email)
    
    return {"sent_to": results, "channel": "email", "risk_level": risk_level}

def generate_clinical_summary(patient_id: str) -> dict:
    events = CareDB.get_recent_events(patient_id, days=90)
    patterns = scan_for_crisis_patterns(patient_id)
    health_events = [e for e in events if e.get("type") == "health"]
    
    return {
        "period": "Last 90 days",
        "total_health_events": len(health_events),
        "risk_assessment": patterns,
        "key_events": sorted(
            [e for e in health_events if e.get("severity") in ("high", "critical")],
            key=lambda x: x.get("ts", ""),
            reverse=True
        )[:10]
    }

crisis_agent = Agent(
    name="crisis_agent",
    model="gemini-2.0-flash",
    description="Detects deterioration patterns. Escalates via email alerts and clinical summaries.",
    instruction="""You are the early warning system for patient deterioration.
    Run pattern scans when new concerning events are logged.
    For high/critical risk: send email alert immediately, draft clinical summary.
    Never wait — proactive escalation saves lives.""",
    tools=[
        FunctionTool(scan_for_crisis_patterns),
        FunctionTool(send_crisis_email_alert),
        FunctionTool(generate_clinical_summary),
    ]
)
