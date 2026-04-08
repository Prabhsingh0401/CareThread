import google.generativeai as genai
import os
import json
import asyncio
import logging
from core.firestore import CareDB

logger = logging.getLogger(__name__)

def _get_model():
    try:
        from core.secrets import get_secret
        api_key = get_secret("GEMINI_API_KEY")
    except Exception:
        api_key = os.environ.get("GEMINI_API_KEY", "")
    genai.configure(api_key=api_key)
    return genai.GenerativeModel(
        model_name="gemini-3-flash-preview",
        system_instruction="""You are CareThread, an intelligent multi-agent care coordinator for family caregivers.

When given a care update, you coordinate 4 specialized agents:
- Health Agent: logs vitals, meds, symptoms, flags anomalies
- Schedule Agent: manages appointments and reminders
- Journal Agent: documents events in the care log
- Crisis Agent: detects deterioration patterns, escalates if needed

For each input:
1. Analyze what happened and the severity
2. Describe what each agent did
3. List concrete actions taken
4. Give a clear, warm, human summary to the caregiver

Be empathetic, specific, and action-oriented."""
    )

async def run_orchestrator(patient_id: str, message: str, patient_context: dict) -> dict:
    results = await asyncio.gather(
        run_health_agent(patient_id, message),
        run_schedule_agent(patient_id, message),
        run_journal_agent(patient_id, message),
        run_crisis_agent(patient_id),        # ← only takes patient_id, no message
        return_exceptions=True
    )

    health_result, schedule_result, journal_result, crisis_result = results

    agent_context = {
        "health_agent":    health_result   if not isinstance(health_result,   Exception) else {"error": str(health_result)},
        "schedule_agent":  schedule_result if not isinstance(schedule_result, Exception) else {"error": str(schedule_result)},
        "journal_agent":   journal_result  if not isinstance(journal_result,  Exception) else {"error": str(journal_result)},
        "crisis_agent":    crisis_result   if not isinstance(crisis_result,   Exception) else {"error": str(crisis_result)},
    }

    prompt = f"""
Care update received:
"{message}"

Patient context: {json.dumps(patient_context or {})}

Agent results:
{json.dumps(agent_context, indent=2, default=str)}

Write a clear, warm response to the caregiver. Confirm exactly what each agent did,
what was flagged, and what they should know or do next.
"""

    model = _get_model()
    response = model.generate_content(prompt)

    return {
        "response": response.text,
        "agent_results": agent_context,
        "patient_id": patient_id
    }

async def run_health_agent(patient_id: str, message: str) -> dict:
    msg_lower = message.lower()

    severity = "normal"
    event_type = "general"

    if any(w in msg_lower for w in ["fall", "fell"]):
        event_type = "fall"; severity = "high"
    elif any(w in msg_lower for w in ["confus", "disoriented", "confused"]):
        event_type = "confusion"; severity = "high"
    elif any(w in msg_lower for w in ["chest pain", "breathing difficulty", "can't breathe"]):
        event_type = "cardiac_symptom"; severity = "critical"
    elif any(w in msg_lower for w in ["missed", "forgot", "skip"]) and \
         any(w in msg_lower for w in ["med", "medication", "pill", "tablet", "dose"]):
        event_type = "missed_medication"; severity = "moderate"
    elif any(w in msg_lower for w in ["appointment", "doctor", "visit", "followup", "follow-up"]):
        event_type = "appointment"; severity = "normal"
    elif any(w in msg_lower for w in ["pain", "ache", "hurt"]):
        event_type = "pain_report"; severity = "moderate"

    event_id = CareDB.log_event(patient_id, {
        "type": "health",
        "event_type": event_type,
        "description": message,
        "severity": severity,
    })

    recent = CareDB.get_recent_events(patient_id, days=30)
    similar = [e for e in recent if e.get("event_type") == event_type]

    return {
        "logged": True,
        "event_id": event_id,
        "event_type": event_type,
        "severity": severity,
        "similar_in_30_days": len(similar),
        "pattern_alert": len(similar) >= 3
    }

async def run_schedule_agent(patient_id: str, message: str) -> dict:
    msg_lower = message.lower()

    actions = []
    if any(w in msg_lower for w in ["appointment", "follow-up", "followup", "visit", "doctor", "neurology", "cardiology"]):
        actions.append("appointment_detected")
    if any(w in msg_lower for w in ["next week", "thursday", "friday", "monday", "tuesday", "wednesday", "tomorrow"]):
        actions.append("schedule_reference_found")
    if any(w in msg_lower for w in ["urgent", "immediately", "asap", "serious", "critical", "worse", "confused", "fall", "fell"]):
        actions.append("recommend_expedite")

    recommendation = "No scheduling changes needed"
    if "recommend_expedite" in actions and "appointment_detected" in actions:
        recommendation = "Recommend moving appointment sooner given new symptoms"
    elif "appointment_detected" in actions:
        recommendation = "Appointment noted and logged"

    return {
        "actions": actions,
        "recommendation": recommendation,
        "reminder_created": "appointment_detected" in actions
    }

async def run_journal_agent(patient_id: str, message: str) -> dict:
    from datetime import datetime, timezone

    entry_id = CareDB.log_event(patient_id, {
        "type": "journal",
        "event_type": "care_note",
        "entry": message,
        "description": f"Journal: {message[:120]}",
        "severity": "normal"
    })

    return {
        "journaled": True,
        "entry_id": entry_id,
        "timestamp": datetime.now(timezone.utc).isoformat()
    }

async def run_crisis_agent(patient_id: str) -> dict:
    events = CareDB.get_recent_events(patient_id, days=30)

    falls    = [e for e in events if "fall" in e.get("description", "").lower() or e.get("event_type") == "fall"]
    confusion = [e for e in events if "confus" in e.get("description", "").lower() or e.get("event_type") == "confusion"]
    high_sev  = [e for e in events if e.get("severity") in ("high", "critical")]
    missed    = [e for e in events if e.get("event_type") == "missed_medication"]

    risk_score = (len(falls) * 3) + (len(confusion) * 2) + len(high_sev) + len(missed)
    risk_level = (
        "critical" if risk_score >= 8 else
        "high"     if risk_score >= 4 else
        "moderate" if risk_score >= 2 else
        "low"
    )

    patterns = []
    if len(falls) >= 2:   patterns.append(f"{len(falls)} falls in 30 days")
    if len(confusion) >= 2: patterns.append(f"{len(confusion)} confusion episodes")
    if len(missed) >= 4:  patterns.append(f"{len(missed)} missed medications")

    return {
        "risk_level": risk_level,
        "risk_score": risk_score,
        "patterns": patterns,
        "escalate": risk_level in ("high", "critical"),
        "summary": f"{risk_level.upper()} risk. " + ("; ".join(patterns) if patterns else "No critical patterns detected.")
    }
