from fastapi import FastAPI, UploadFile, File, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
import shutil
from pathlib import Path
import sys
import threading
import json
import asyncio
from datetime import datetime

# Ensure the project root is on the Python path
PROJECT_ROOT = Path(__file__).parent
sys.path.insert(0, str(PROJECT_ROOT))

from Agents.loader_agent import run_loader_agent_for_folder, run_loader_agent_for_file
from Agents.qa_agent import generate_answer, get_llm_status
from Agents.email_agent import (
    start_polling_thread,
    process_unread_emails,
    get_email_status,
    email_events,
)
from utils.metadata_store import save_document_metadata, get_all_metadata

app = FastAPI(title="RFP Pipeline API")

# Enable CORS for the frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

DATA_DIR = PROJECT_ROOT / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

# Track processing status per file
processing_status = {}

# ── SSE subscriber management ───────────────────────────────────────────────
_sse_subscribers: list[asyncio.Queue] = []
_sse_lock = threading.Lock()


def _broadcast_sse(event_type: str, data: dict):
    """Send an event to all connected SSE subscribers."""
    payload = {"type": event_type, "data": data, "timestamp": datetime.now().isoformat()}
    with _sse_lock:
        for q in _sse_subscribers:
            try:
                q.put_nowait(payload)
            except asyncio.QueueFull:
                pass


class QuestionRequest(BaseModel):
    question: str


# ── Background email-event relay ─────────────────────────────────────────────
def _email_event_relay():
    """
    Daemon thread: reads events from email_agent's queue and relays them
    to all SSE subscribers via _broadcast_sse.
    """
    while True:
        try:
            event = email_events.get(timeout=2)
            _broadcast_sse(event["type"], event["data"])
        except Exception:
            pass  # queue.Empty or other — just loop


# ── Startup / Shutdown ───────────────────────────────────────────────────────
@app.on_event("startup")
async def startup_event():
    # Start email polling in background
    poll_interval = 60  # seconds
    start_polling_thread(interval_sec=poll_interval)
    print(f"[Startup] Email polling started (every {poll_interval}s)")

    # Start the relay that bridges email_events → SSE subscribers
    relay_thread = threading.Thread(target=_email_event_relay, daemon=True, name="sse-relay")
    relay_thread.start()


# ── SSE Endpoint ─────────────────────────────────────────────────────────────
@app.get("/api/events")
async def sse_events(request: Request):
    """Server-Sent Events stream for real-time dashboard updates."""
    subscriber_queue: asyncio.Queue = asyncio.Queue(maxsize=50)

    with _sse_lock:
        _sse_subscribers.append(subscriber_queue)

    async def event_generator():
        try:
            # Send initial heartbeat
            yield f"data: {json.dumps({'type': 'connected', 'data': {}})}\n\n"

            while True:
                # Check if client disconnected
                if await request.is_disconnected():
                    break

                try:
                    event = await asyncio.wait_for(subscriber_queue.get(), timeout=30)
                    yield f"data: {json.dumps(event)}\n\n"
                except asyncio.TimeoutError:
                    # Send keepalive ping every 30s
                    yield f"data: {json.dumps({'type': 'ping', 'data': {}})}\n\n"
        finally:
            with _sse_lock:
                if subscriber_queue in _sse_subscribers:
                    _sse_subscribers.remove(subscriber_queue)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


# ── Email API Endpoints ─────────────────────────────────────────────────────
@app.get("/api/email/status")
async def email_status():
    """Return the current email agent connection and polling status."""
    return get_email_status()


@app.post("/api/email/check")
async def email_check_now():
    """Trigger an immediate email check (runs in background thread)."""
    def _check():
        try:
            ingested = process_unread_emails()
            if ingested:
                _broadcast_sse("email_check_complete", {
                    "new_documents": ingested,
                    "count": len(ingested),
                })
            else:
                _broadcast_sse("email_check_complete", {
                    "new_documents": [],
                    "count": 0,
                })
        except Exception as e:
            print(f"[Email Check] Error: {e}")
            _broadcast_sse("email_check_complete", {
                "new_documents": [],
                "count": 0,
                "error": str(e),
            })

    thread = threading.Thread(target=_check, daemon=True)
    thread.start()
    return {"status": "checking", "message": "Email check triggered in background"}


# ── Upload Endpoint ──────────────────────────────────────────────────────────
def _process_pdf_background(file_path: str, filename: str):
    """Run the heavy PDF parsing + embedding in a background thread."""
    try:
        processing_status[filename] = "processing"
        run_loader_agent_for_file(file_path)
        save_document_metadata(filename, source="Manual Web Upload")
        processing_status[filename] = "done"
        print(f"[Background] Finished processing {filename}")

        # Push SSE event for processing completion
        _broadcast_sse("processing_complete", {
            "filename": filename,
            "status": "done",
            "source": "Manual Web Upload",
        })
    except Exception as e:
        processing_status[filename] = f"error: {str(e)}"
        print(f"[Background] Error processing {filename}: {e}")

        _broadcast_sse("processing_error", {
            "filename": filename,
            "error": str(e),
        })


@app.post("/api/upload")
async def upload_pdf(file: UploadFile = File(...)):
    if not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are allowed.")

    file_path = DATA_DIR / file.filename
    with open(file_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

    # Save metadata immediately so it appears in the dashboard
    meta = save_document_metadata(file.filename, source="Manual Web Upload")

    # Kick off heavy processing in background thread so the API responds fast
    thread = threading.Thread(
        target=_process_pdf_background,
        args=(str(file_path), file.filename),
        daemon=True
    )
    thread.start()
    processing_status[file.filename] = "processing"

    # Push SSE event: new upload received
    _broadcast_sse("new_document", {
        "filename": file.filename,
        "source": "Manual Web Upload",
        "metadata": meta,
    })

    return {
        "filename": file.filename,
        "status": "Successfully uploaded and parsing in background",
        "metadata": meta
    }


@app.get("/api/upload/status/{filename}")
async def get_upload_status(filename: str):
    status = processing_status.get(filename, "unknown")
    return {"filename": filename, "status": status}


@app.post("/api/ask")
async def ask_question(req: QuestionRequest):
    if not req.question.strip():
        raise HTTPException(status_code=400, detail="Question cannot be empty.")

    try:
        result = generate_answer(req.question)
        # generate_answer now returns {"answer": str, "llm_used": str}
        if isinstance(result, dict):
            return {"question": req.question, "answer": result["answer"], "llm_used": result.get("llm_used", "unknown")}
        else:
            # Backward compat: if it returns a plain string
            return {"question": req.question, "answer": result, "llm_used": "unknown"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error generating answer: {str(e)}")


@app.get("/api/health")
async def health_check():
    """Return system health: LLM, Pinecone, and email status."""
    llm = get_llm_status()
    email = get_email_status()
    return {
        "status": "ok",
        "llm": llm,
        "email": {
            "connected": email.get("connected", False),
            "polling": email.get("polling", False),
        },
        "timestamp": datetime.now().isoformat(),
    }

@app.get("/api/documents")
async def list_documents():
    files = [f.name for f in DATA_DIR.iterdir() if f.is_file() and f.suffix.lower() == ".pdf"]
    meta = get_all_metadata()

    docs_detailed = []
    for f in files:
        if f in meta:
            doc_info = meta[f].copy()
            doc_info["processing_status"] = processing_status.get(f, "done")
            docs_detailed.append(doc_info)
        else:
            docs_detailed.append({
                "name": f,
                "domain": "Unknown",
                "date_received": datetime.now().strftime("%Y-%m-%d"),
                "time_received": "00:00",
                "source": "Disk",
                "processing_status": processing_status.get(f, "done")
            })

    return {"documents": docs_detailed}
