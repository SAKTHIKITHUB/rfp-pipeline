"""
Simple JSON store for document metadata (name, domain, received time)
to be consumed by the UI dashboard.
"""

import json
from pathlib import Path
from datetime import datetime

PROJECT_ROOT = Path(__file__).parent.parent
METADATA_FILE = PROJECT_ROOT / "parsed" / "metadata.json"

def init_metadata():
    if not METADATA_FILE.parent.exists():
        METADATA_FILE.parent.mkdir(parents=True)
    if not METADATA_FILE.exists():
        with open(METADATA_FILE, "w", encoding="utf-8") as f:
            json.dump({}, f)

def get_all_metadata():
    init_metadata()
    try:
        with open(METADATA_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}

def save_document_metadata(filename: str, domain: str = "Unknown", source: str = "Upload"):
    init_metadata()
    data = get_all_metadata()
    
    # Simple logic to guess domain if not provided
    if domain == "Unknown":
        lower_name = filename.lower()
        if any(word in lower_name for word in ["tech", "software", "infrastructure", "ai"]):
            domain = "AI & Tech"
        elif any(word in lower_name for word in ["health", "medical", "clinic"]):
            domain = "Healthcare"
        elif any(word in lower_name for word in ["finance", "bank"]):
            domain = "Finance"
        else:
            domain = "General"

    now = datetime.now()
    data[filename] = {
        "name": filename,
        "date_received": now.strftime("%Y-%m-%d"),
        "time_received": now.strftime("%I:%M %p"),
        "domain": domain,
        "source": source
    }
    
    with open(METADATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4)
    
    return data[filename]
