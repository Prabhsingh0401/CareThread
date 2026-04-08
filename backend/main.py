from fastapi import FastAPI, HTTPException, WebSocket
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional
import os, json, asyncio, logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(title="CareThread API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/health")
async def health_check():
    return {"status": "ok", "service": "carethread"}

@app.get("/")
async def root():
    return {"message": "CareThread API running", "version": "1.0.0"}

class CareInput(BaseModel):
    message: str
    patient_id: str
    credentials: Optional[dict] = None

class PatientCreate(BaseModel):
    name: str
    dob: Optional[str] = None
    conditions: Optional[list] = []
    medications: Optional[list] = []
    emergency_contacts: Optional[list] = []

@app.post("/api/care/process")
async def process_care_event(body: CareInput):
    try:
        from agents.orchestrator import run_orchestrator
        from core.firestore import CareDB
        
        patient = CareDB.get_patient(body.patient_id) or {}
        result = await run_orchestrator(body.patient_id, body.message, patient)
        return {"success": True, **result}
    except Exception as e:
        logger.error(f"Orchestrator error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/patients")
async def create_patient(body: PatientCreate):
    import uuid
    from core.firestore import CareDB
    patient_id = str(uuid.uuid4())
    CareDB.upsert_patient(patient_id, body.model_dump())
    return {"patient_id": patient_id, "name": body.name}

@app.get("/api/patients/{patient_id}/timeline")
async def get_timeline(patient_id: str, days: int = 30):
    from core.firestore import CareDB
    events = CareDB.get_recent_events(patient_id, days=days)
    return {"events": events, "count": len(events)}

@app.websocket("/ws/{patient_id}")
async def websocket_endpoint(websocket: WebSocket, patient_id: str):
    await websocket.accept()
    try:
        while True:
            data = await websocket.receive_text()
            body = json.loads(data)
            
            await websocket.send_json({"type": "thinking", "agents": [
                "Health Agent", "Schedule Agent", 
                "Journal Agent", "Crisis Agent"
            ]})
            
            from agents.orchestrator import run_orchestrator
            from core.firestore import CareDB
            
            patient = CareDB.get_patient(patient_id) or {}
            result = await run_orchestrator(patient_id, body["message"], patient)
            
            await websocket.send_json({"type": "result", "success": True, **result})
    except Exception as e:
        try:
            await websocket.send_json({"type": "error", "message": str(e)})
        except:
            pass

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", 8080)))
