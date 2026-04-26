"""
RFP Document Intelligence Pipeline -- Main Orchestrator

This script runs the full RAG pipeline:
  1. (Optional) Download PDFs from Azure Blob Storage
  2. Parse PDFs, chunk text, and upload to Qdrant (or save locally)
  3. Answer questions using retrieved context + OpenAI (or mock fallback)

Usage:
    python main.py
"""

import os
import sys
from pathlib import Path

# Ensure the project root is on the Python path
PROJECT_ROOT = Path(__file__).parent
sys.path.insert(0, str(PROJECT_ROOT))

# --- Step 0: Ensure required directories exist ---
data_dir = PROJECT_ROOT / "data"
parsed_dir = PROJECT_ROOT / "parsed"
data_dir.mkdir(parents=True, exist_ok=True)
parsed_dir.mkdir(parents=True, exist_ok=True)

# --- Step 1: Optional Azure download ---
try:
    from utils.azure_downloader import download_pdfs_from_azure
except Exception:
    def download_pdfs_from_azure(*args, **kwargs):
        print("[Azure] Azure downloader unavailable -- skipping")

# Uncomment the line below to download PDFs from Azure (requires credentials in .env):
# download_pdfs_from_azure()

# --- Step 2: Load PDFs, chunk, and upload to Qdrant ---
from Agents.loader_agent import run_loader_agent_for_folder

pdf_files = list(data_dir.glob("*.pdf"))
if pdf_files:
    print(f"\n[INFO] Found {len(pdf_files)} PDF(s) in {data_dir}")
    run_loader_agent_for_folder(str(data_dir))
else:
    print(f"\n[WARN] No PDF files found in {data_dir}/")
    print("   Place your RFP PDF files in the data/ folder and re-run.")
    print("   Continuing with existing chunks (if available)...\n")

# --- Step 3: Run the Q&A pipeline ---
questions_file = data_dir / "questions.txt"
if questions_file.exists():
    from Agents.qa_agent import run_qa_pipeline
    run_qa_pipeline(str(questions_file))
else:
    print(f"\n[ERROR] Questions file not found: {questions_file}")
    print("   Create data/questions.txt with one question per line.")
