"""
Loader Agent: Parses PDFs, chunks text with metadata, and uploads to Pinecone (or saves locally).
"""

import os
import sys
from pathlib import Path

# Ensure project root is on path
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from utils.fallback_loader import FallbackPDFLoader
from utils.chunk_processor import process_chunks
from utils.pinecone_client import upload_chunks_to_pinecone
from utils.save_text import append_parsed_text


def run_loader_agent_for_file(file_path):
    """
    Process a single PDF: parse -> smart chunk with metadata -> upload to Pinecone (or save locally).
    """
    pdf_file = Path(file_path)
    if pdf_file.suffix.lower() != ".pdf":
        print(f"[LoaderAgent] [WARN] Not a PDF: {pdf_file.name}")
        return

    print(f"\n[LoaderAgent] Processing: {pdf_file.name}")

    # Load and fallback-parse the PDF
    loader = FallbackPDFLoader(str(pdf_file))
    docs = loader.load()

    if not docs:
        print(f"[LoaderAgent] [WARN] No content extracted from: {pdf_file.name}")
        return

    # Save full text to consolidated file
    append_parsed_text(docs, pdf_file.name)

    # Preview parsed content
    preview = docs[0].page_content if docs else ""
    print(f"\n[Parsed Text Preview]\n{preview[:500]}\n...")

    # Smart section-aware chunking with metadata extraction
    enriched_chunks = process_chunks(docs, pdf_file.name)

    if not enriched_chunks:
        print(f"[LoaderAgent] [WARN] No chunks produced from: {pdf_file.name}")
        return

    # Upload enriched chunks (with metadata) to Pinecone or local fallback
    upload_chunks_to_pinecone(enriched_chunks)
    print(f"[LoaderAgent] Processed {len(enriched_chunks)} enriched chunks from {pdf_file.name}")
    print(f"\n[OK] PDF processed. Total chunks: {len(enriched_chunks)}")


def run_loader_agent_for_folder(folder_path="data/"):
    """
    Process all PDFs in a folder: parse -> chunk -> upload to Pinecone.
    """
    folder = Path(folder_path)
    pdf_files = [f for f in folder.iterdir() if f.suffix.lower() == ".pdf"]

    if not pdf_files:
        print(f"[LoaderAgent] No PDF files found in: {folder}")
        return

    for pdf_file in pdf_files:
        run_loader_agent_for_file(str(pdf_file))

    print(f"\n[OK] All PDFs in folder processed.")
