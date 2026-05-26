"""
Email Ingestion Agent: Polls for unread emails, extracts PDF attachments, 
and processes them through the loader agent.

Exposes a shared event queue for real-time SSE notifications to the dashboard.
"""

import os
import imaplib
import email
from email.header import decode_header
from pathlib import Path
import time
import sys
import threading
import queue
from datetime import datetime

PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

try:
    from dotenv import load_dotenv
    load_dotenv(PROJECT_ROOT / ".env")
except ImportError:
    pass

from Agents.loader_agent import run_loader_agent_for_file
from utils.metadata_store import save_document_metadata

# ── Shared event queue for SSE push ──────────────────────────────────────────
# Other modules (e.g. app.py) read from this queue to push real-time events.
email_events = queue.Queue(maxsize=200)

# ── Agent state (thread-safe reads) ──────────────────────────────────────────
_status_lock = threading.Lock()
_agent_status = {
    "connected": False,
    "last_check": None,
    "last_error": None,
    "documents_ingested": 0,
    "polling": False,
    "poll_interval": 60,
}


def _push_event(event_type: str, data: dict):
    """Push an event to the shared queue (non-blocking, drops if full)."""
    event = {"type": event_type, "data": data, "timestamp": datetime.now().isoformat()}
    try:
        email_events.put_nowait(event)
    except queue.Full:
        pass  # Drop oldest-style: queue is bounded


def get_email_status() -> dict:
    """Return a snapshot of the agent's current status."""
    with _status_lock:
        return dict(_agent_status)


def _set_status(**kwargs):
    with _status_lock:
        _agent_status.update(kwargs)


# Config
EMAIL_USER = os.getenv("EMAIL_ACCOUNT")
EMAIL_PASS = os.getenv("EMAIL_PASSWORD")
EMAIL_SERVER = os.getenv("EMAIL_SERVER", "imap.gmail.com")
EMAIL_FOLDER = os.getenv("EMAIL_FOLDER", "INBOX")

DATA_DIR = PROJECT_ROOT / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)


def decode_mime_words(s):
    if not s:
        return ""
    decoded_words = decode_header(s)
    result = ""
    for word, charset in decoded_words:
        if isinstance(word, bytes):
            if charset:
                try:
                    result += word.decode(charset)
                except Exception:
                    result += word.decode("utf-8", errors="ignore")
            else:
                result += word.decode("utf-8", errors="ignore")
        else:
            result += str(word)
    return result


def connect_imap():
    if not EMAIL_USER or not EMAIL_PASS:
        _set_status(connected=False, last_error="No email credentials in .env")
        print("[Email Agent] No email credentials provided in .env, skipping ingestion.")
        return None
    try:
        mail = imaplib.IMAP4_SSL(EMAIL_SERVER, timeout=10)
        mail.login(EMAIL_USER, EMAIL_PASS)
        _set_status(connected=True, last_error=None)
        return mail
    except imaplib.IMAP4.error as auth_err:
        _set_status(connected=False, last_error=f"Auth Error: {auth_err}")
        print(f"[Email Agent] Authentication failed (check App Password): {auth_err}")
        return None
    except Exception as e:
        _set_status(connected=False, last_error=f"Connection Error: {str(e)}")
        print(f"[Email Agent] Failed to connect: {e}")
        return None


def process_unread_emails() -> list:
    """
    Check for unread emails, download PDF attachments, and process them.
    Only looks at emails received SINCE the agent started (or today's date).
    Returns list of filenames that were newly ingested.
    """
    ingested = []
    mail = connect_imap()
    if not mail:
        return ingested

    try:
        mail.select(EMAIL_FOLDER)

        # Only search for UNSEEN emails from today onwards to avoid
        # processing thousands of old unread emails
        since_date = datetime.now().strftime("%d-%b-%Y")  # e.g. "22-Apr-2026"
        status, messages = mail.search(None, f'(UNSEEN SINCE {since_date})')
        if status != "OK" or not messages[0]:
            print("[Email Agent] No new unread messages since today.")
            _set_status(last_check=datetime.now().isoformat())
            mail.logout()
            return ingested

        message_ids = messages[0].split()

        # Limit to most recent 20 emails per check to avoid overload
        MAX_PER_CHECK = 20
        if len(message_ids) > MAX_PER_CHECK:
            print(f"[Email Agent] Found {len(message_ids)} messages, processing latest {MAX_PER_CHECK}")
            message_ids = message_ids[-MAX_PER_CHECK:]
        else:
            print(f"[Email Agent] Found {len(message_ids)} unread messages since today.")

        for uid in message_ids:
            res, msg_data = mail.fetch(uid, "(RFC822)")
            if res != "OK":
                continue

            for response_part in msg_data:
                if isinstance(response_part, tuple):
                    msg = email.message_from_bytes(response_part[1])
                    subject = decode_mime_words(msg.get("Subject"))
                    from_ = decode_mime_words(msg.get("From"))

                    # Quick scan: does this email have any PDF attachments?
                    has_pdf = False
                    for part in msg.walk():
                        fname = part.get_filename()
                        if fname:
                            fname = decode_mime_words(fname)
                        if fname and fname.lower().endswith(".pdf"):
                            has_pdf = True
                            break

                    if not has_pdf:
                        # Skip non-PDF emails silently to reduce noise
                        continue

                    print(f"[Email Agent] Processing email from: {from_} - Subject: {subject}")

                    # Check all parts of the email for attachments
                    for part in msg.walk():
                        if part.get_content_maintype() == "multipart":
                            continue
                        
                        filename = part.get_filename()
                        if filename:
                            filename = decode_mime_words(filename)

                        # Even if Content-Disposition is missing, if it's a PDF filename, we process it
                        if filename and filename.lower().endswith(".pdf"):
                            print(f"[Email Agent] Found PDF attachment: {filename}")
                            # Clean filename
                            clean_filename = "".join(c for c in filename if c.isalnum() or c in "._- ")
                            file_path = DATA_DIR / clean_filename

                            # Save attachment
                            with open(file_path, "wb") as f:
                                f.write(part.get_payload(decode=True))

                            # Save metadata
                            meta = save_document_metadata(
                                clean_filename,
                                domain="Unknown",
                                source=f"Email: {from_}"
                            )

                            # Push SSE event: new document received
                            _push_event("new_document", {
                                "filename": clean_filename,
                                "source": f"Email: {from_}",
                                "subject": subject,
                                "metadata": meta,
                            })

                            # Process PDF through loader agent
                            print(f"[Email Agent] Passing {clean_filename} to Loader Agent...")
                            try:
                                run_loader_agent_for_file(str(file_path))
                                _push_event("processing_complete", {
                                    "filename": clean_filename,
                                    "status": "done",
                                })
                                print(f"[Email Agent] Successfully processed {clean_filename}")
                            except Exception as proc_err:
                                _push_event("processing_error", {
                                    "filename": clean_filename,
                                    "error": str(proc_err),
                                })
                                print(f"[Email Agent] Processing error for {clean_filename}: {proc_err}")

                            ingested.append(clean_filename)
                            _set_status(documents_ingested=_agent_status["documents_ingested"] + 1)

        mail.logout()
    except Exception as e:
        print(f"[Email Agent] Error during processing: {e}")
        _set_status(last_error=str(e))

    _set_status(last_check=datetime.now().isoformat())
    return ingested


def start_polling(interval_sec=60):
    """Start endless polling loop for the background service."""
    _set_status(polling=True, poll_interval=interval_sec)
    print(f"[Email Agent] Starting IMAP poller every {interval_sec} seconds...")
    while True:
        try:
            process_unread_emails()
        except Exception as e:
            print(f"[Email Agent] Error in polling loop: {e}")
            _set_status(last_error=str(e))
        time.sleep(interval_sec)


def start_polling_thread(interval_sec=60):
    """Launch polling in a daemon thread. Safe to call from FastAPI startup."""
    thread = threading.Thread(
        target=start_polling,
        args=(interval_sec,),
        daemon=True,
        name="email-poller",
    )
    thread.start()
    return thread


if __name__ == "__main__":
    # Test just once if script run directly
    process_unread_emails()
