# RFP Document Intelligence System
### A RAG-Based AI Pipeline for Automated RFP Question Answering

---

## 1. Project Overview

**Title:** RFP Document Intelligence — AI-Powered Question Answering System

**Domain:** Natural Language Processing / Information Retrieval / Generative AI

**Objective:** Build an intelligent system that reads RFP (Request for Proposal) PDF documents and automatically generates accurate, context-grounded answers to specific questions using a RAG (Retrieval-Augmented Generation) pipeline.

**Problem Statement:**
RFP documents are typically 50–200+ pages long. Staff spend hours manually reading through these documents to find answers to evaluation questions. This project automates that process by:
- Automatically extracting RFPs from incoming emails
- Parsing PDF documents with multi-method fallback
- Splitting content into searchable chunks
- Storing them as vector embeddings in Pinecone
- Retrieving the most relevant sections for any given question
- Generating professional, document-grounded answers using Ollama 3

---

## 2. What is RAG?

**RAG = Retrieval-Augmented Generation**

RAG is an AI architecture pattern that improves LLM (Large Language Model) responses by grounding them in real data. It consists of three steps:

| Step | Name | Description |
|------|------|-------------|
| 1 | **Retrieve** | Search a vector database for document chunks most relevant to the question |
| 2 | **Augment** | Inject retrieved chunks as context into the LLM prompt |
| 3 | **Generate** | The LLM produces an answer based on the provided context |

**Why RAG instead of just using an LLM directly?**

| Approach | Behavior |
|----------|----------|
| LLM Only (e.g., ChatGPT) | Makes up answers — no access to your specific documents (hallucination) |
| RAG Pipeline (this project) | Answers only from your documents — factual, verifiable, trustworthy |

---

## 3. System Architecture

```
                          RFP DOCUMENT INTELLIGENCE PIPELINE
    
    ┌─────────────────────── INGESTION PHASE ──────────────────────┐
    │                                                               │
    │  ┌──────────┐   ┌──────────┐   ┌──────────────┐   ┌───────┐ │
    │  │ Email    │──>│ PDF File │──>│ PDF Parser   │──>│ Text  │ │
    │  │ Webhook  │   │ (data/)  │   │ (3 methods)  │   │ Chunk │ │
    │  └──────────┘   └──────────┘   │              │   │(800-c)│ │
    │                                │ 1.pdfplumber │   └───────┘ │
    │                                │ 2.Unstruct.  │       │     │
    │                                │ 3.OCR        │       ▼     │
    │                                └──────────────┘   ┌───────┐ │
    │                                                   │Vector │ │
    │                                                   │Embed  │ │
    │                                                   │(384-d)│ │
    │                                                   └───┬───┘ │
    │                                                       │     │
    │                                                       ▼     │
    │                                                  ┌─────────┐│
    │                                                  │ Pinecone││
    │                                                  │(Vector  ││
    │                                                  │  DB)    ││
    │                                                  └────┬────┘│
    └───────────────────────────────────────────────────────┼──────┘
                                                            │
    ┌───────────────────── QUERY PHASE ─────────────────────┼──────┐
    │                                                       │      │
    │  ┌──────────┐   ┌──────────┐   ┌──────────┐          │      │
    │  │ Question │──>│ Embed    │──>│ Vector   │──────────>│      │
    │  │ (Web UI) │   │ Question │   │ Search   │ Top 5     │      │
    │  └──────────┘   └──────────┘   └──────────┘ matches   │      │
    │                                      │                       │
    │                                      ▼                       │
    │                               ┌──────────────┐               │
    │                               │   Context    │               │
    │                               │  + Question  │               │
    │                               └──────┬───────┘               │
    │                                      │                       │
    │                                      ▼                       │
    │                               ┌──────────────┐               │
    │                               │   Ollama 3   │               │
    │                               │   (LLM)      │               │
    │                               └──────┬───────┘               │
    │                                      │                       │
    │                                      ▼                       │
    │                               ┌──────────────┐               │
    │                               │   Answer     │               │
    │                               │ (Dashboard)  │               │
    │                               └──────────────┘               │
    └──────────────────────────────────────────────────────────────┘
```

---

## 4. Technology Stack

| Component | Technology | Purpose |
|-----------|-----------|---------|
| **Frontend** | Vercel (HTML/CSS/JS) | Interactive web dashboard and chat UI |
| **Backend** | Render (Python) | Core API, Email routing, RAG orchestration |
| **Language** | Python 3.13 | Core development language |
| **LLM** | Ollama 3 | Answer generation from retrieved context |
| **Vector Database** | Pinecone | Stores and searches document embeddings |
| **Embedding Model** | all-MiniLM-L6-v2 | Converts text to 384-dimensional vectors |
| **PDF Parsing** | pdfplumber + Unstructured + PyMuPDF | Multi-layer document extraction |
| **Text Splitting** | LangChain RecursiveCharacterTextSplitter | Smart chunking with overlap |
| **Ingestion** | Email Parsing | Automatically captures RFP attachments from emails |

---

## 5. Project Structure

```
code/
├── main.py                     # Entry point — orchestrates the pipeline
├── Agents/
│   ├── loader_agent.py         # Document ingestion agent
│   └── qa_agent.py             # Question-answering agent (RAG core)
├── utils/
│   ├── fallback_loader.py      # 3-method PDF parser with fallback
│   ├── qdrant_client.py        # Vector DB upload + local fallback
│   ├── save_text.py            # Text file utilities
│   └── azure_downloader.py     # Optional cloud PDF download
├── data/
│   ├── questions.txt           # 14 RFP evaluation questions
│   └── (PDF files placed here)
├── parsed/
│   └── local_chunks.json       # Local fallback chunk storage
├── output.txt                  # Generated Q&A answers
├── requirements.txt            # Python dependencies
├── .env                        # API keys (not committed to git)
└── .env.example                # Template for environment setup
```

---

## 6. Module Descriptions

### 6.1 main.py — Pipeline Orchestrator
- Creates required directories (`data/`, `parsed/`)
- Calls `loader_agent` to process all PDFs
- Calls `qa_agent` to generate answers
- Handles the full pipeline lifecycle

### 6.2 loader_agent.py — Document Ingestion Agent
- Scans `data/` directory for PDF files
- Uses `FallbackPDFLoader` for robust parsing
- Splits documents into 800-character chunks with 100-character overlap
- Uploads vector embeddings to Qdrant Cloud

### 6.3 qa_agent.py — Question-Answering Agent
- Loads questions from the web UI
- For each question:
  1. Converts question to a vector embedding
  2. Performs semantic search in Pinecone (top 5 results)
  3. Constructs prompt with retrieved context
  4. Sends to Ollama 3 for answer generation
- Returns the generated answer to the frontend
- **LLM Priority Chain:** Ollama 3 → OpenAI → Mock Answers

### 6.4 fallback_loader.py — Multi-Method PDF Parser
Three parsing layers with automatic fallback:
1. **pdfplumber** — Best for standard text-based PDFs
2. **UnstructuredPDFLoader** — Handles complex layouts and tables
3. **PyMuPDF + Tesseract OCR** — For scanned/image-based PDFs

### 6.5 pinecone_client.py — Vector Database Interface
- Converts text chunks to 384-dimensional vectors using sentence-transformers
- Uploads vectors to Pinecone index
- **Fallback:** Saves chunks as local JSON if Pinecone is unavailable

---

## 7. Key Design Decisions

### 7.1 Chunking Strategy
- **Chunk size:** 800 characters
- **Overlap:** 100 characters
- **Method:** RecursiveCharacterTextSplitter (splits at paragraphs → sentences → words)
- **Reason:** Overlap ensures no information is lost at chunk boundaries

### 7.2 Embedding Model Selection
- **Model:** all-MiniLM-L6-v2
- **Dimensions:** 384
- **Reason:** Fast inference, small memory footprint, strong semantic similarity performance

### 7.3 Graceful Degradation
Every component has a fallback:

| Component | Primary | Fallback |
|-----------|---------|----------|
| PDF Parser | pdfplumber | Unstructured → OCR |
| Vector DB | Pinecone | Local JSON + numpy cosine similarity |
| LLM | Ollama 3 | OpenAI → Mock template answers |
| Embedder | sentence-transformers | Return first N chunks (no ranking) |

### 7.4 Semantic Search vs. Keyword Search
| Feature | Keyword Search | Semantic Search (Pinecone) |
|---------|---------------|-------------------------|
| Query: "reduce costs" | Only finds "reduce costs" | Also finds "budget savings", "cost efficiency" |
| Understanding | Literal string matching | Meaning-based matching |
| Accuracy | Low — misses synonyms | High — understands context |

---

## 8. How It Works (Step by Step)

### Phase 1: Document Ingestion
```
1. Email received with RFP PDF or User uploads via Web UI
2. PDF Parser extracts text (tries 3 methods)
3. Text is split into 800-char chunks with 100-char overlap
4. Each chunk is converted to a 384-dim vector by sentence-transformers
5. Vectors are uploaded to Pinecone
```

### Phase 2: Question Answering
```
1. User asks a question in the Web UI
2. For each question:
   a. Question is converted to a 384-dim vector
   b. Pinecone finds the 5 most similar document vectors (cosine similarity)
   c. The matching text chunks are retrieved
   d. A prompt is constructed: Context + Question
   e. Ollama 3 generates an answer grounded in the context
3. Answer and chat history are saved and displayed on Dashboard
```

---

## 9. Sample Questions (from questions.txt)

1. How does your organization align with the Triple Aim goals?
2. Can you share examples of how your services have reduced healthcare costs?
3. What is your transition plan from contract award to operational readiness?
4. What steps do you take to maintain quality and accountability?
5. What is your detailed staffing and scheduling plan?
6. How will you coordinate care between clinic, pharmacy, and wellness staff?
7. Can you walk us through your EMR capabilities and integration?

*...and 7 more evaluation questions*

---

## 10. Cloud Infrastructure

| Service | Provider | Region | Purpose |
|---------|----------|--------|---------|
| **Frontend** | Vercel | Global | Hosts the web user interface |
| **Backend** | Render | TBD | Hosts the Python APIs and Email webhooks |
| **Vector DB** | Pinecone | Global | Store and search document embeddings |
| **LLM** | Ollama 3 | Hosted/Local | Answer generation |
| **Embedding** | Local (sentence-transformers) | Container | Text-to-vector conversion |

---

## 11. How to Run

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Configure API keys (copy .env.example to .env and add keys)
# Required: OLLAMA_HOST (or local instance)
# Optional: PINECONE_API_KEY, PINECONE_ENVIRONMENT

# 3. Place RFP PDF(s) in data/ folder

# 4. Run the pipeline
python main.py

# 5. Check output
# → output.txt contains all Q&A pairs
```

---

## 12. Future Enhancements

- **Agentic Workflows:** Autonomous agents that can draft entire proposals
- **Multi-document support:** Compare answers across multiple RFPs
- **Confidence scoring:** Show how confident the system is in each answer
- **Citation highlighting:** Show which page/paragraph the answer came from

---

## 13. Summary

This project demonstrates a production-ready RAG pipeline that:
- **Parses** any PDF format with 3-layer fallback
- **Chunks** text intelligently with overlap preservation
- **Embeds** chunks as semantic vectors
- **Stores** vectors in Pinecone for millisecond search
- **Retrieves** the most relevant context for any question
- **Generates** accurate, document-grounded answers using Ollama 3
- **Degrades gracefully** at every layer — never crashes

**Core Innovation:** Unlike traditional keyword search, the system understands the *meaning* of questions and finds relevant content even when different words are used.
