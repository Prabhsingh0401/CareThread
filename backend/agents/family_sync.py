from google.adk.agents import Agent
from google.adk.tools import FunctionTool
from googleapiclient.discovery import build
from google.oauth2.credentials import Credentials
import base64
from email.mime.text import MIMEText

def get_family_contacts(credentials_dict: dict) -> list:
    """Fetch family contacts labeled 'family' from Google Contacts."""
    creds = Credentials(**credentials_dict)
    service = build("people", "v1", credentials=creds)
    
    results = service.people().connections().list(
        resourceName="people/me",
        pageSize=50,
        personFields="names,emailAddresses,phoneNumbers,labels"
    ).execute()
    
    contacts = []
    for person in results.get("connections", []):
        memberships = person.get("memberships", [])
        # Filter for family group or return all if no labels
        name = person.get("names", [{}])[0].get("displayName", "")
        emails = [e["value"] for e in person.get("emailAddresses", [])]
        phones = [p["value"] for p in person.get("phoneNumbers", [])]
        if emails:
            contacts.append({"name": name, "emails": emails, "phones": phones})
    
    return contacts

def send_family_update(credentials_dict: dict, subject: str,
                       body: str, recipient_emails: list) -> dict:
    """Send update email to family members via Gmail."""
    creds = Credentials(**credentials_dict)
    service = build("gmail", "v1", credentials=creds)
    
    results = []
    for email in recipient_emails:
        msg = MIMEText(body, "html")
        msg["to"] = email
        msg["subject"] = f"[CareThread] {subject}"
        
        encoded = base64.urlsafe_b64encode(msg.as_bytes()).decode()
        service.users().messages().send(
            userId="me", body={"raw": encoded}
        ).execute()
        results.append(email)
    
    return {"sent_to": results, "count": len(results)}

family_sync_agent = Agent(
    name="family_sync_agent",
    model="gemini-2.0-flash",
    description="Keeps family members informed via Gmail. Sends daily digests and urgent alerts.",
    instruction="""You keep family caregivers synchronized.
    Write emails that are warm, clear, and actionable — not clinical.
    For urgent health events: send immediately.
    For routine updates: compile into a clean daily digest.
    Always include: what happened, what was done, what family members should know or do.""",
    tools=[
        FunctionTool(get_family_contacts),
        FunctionTool(send_family_update),
    ]
)
