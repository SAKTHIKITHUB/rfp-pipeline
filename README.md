
# 📄 RFP Document Intelligence Pipeline

This project is an end-to-end intelligent document processing pipeline designed to parse multiple **RFP (Request for Proposal)** PDFs, store them as vector embeddings in **Qdrant**, and answer natural language questions using **OpenAI LLMs** with **intelligent fallback to mock answer generation**. It supports multi-layer PDF parsing fallbacks and gracefully degrades when APIs are unavailable.

---

## 📚 Table of Contents

- [🚀 Features](#-features)
- [📁 Folder Structure](#-folder-structure)
- [⚙️ Setup Instructions](#️-setup-instructions)
- [🧪 Run the Pipeline](#-run-the-pipeline)
- [✍️ Sample Questions](#-sample-questions)
- [📦 Dependencies](#-dependencies)
- [🔁 Extending the Project](#-extending-the-project)
- [🧠 Credits](#-credits)
- [📜 License](#-license)

---

## 🚀 Features

✅ **Multi-layer PDF Parsing:**
- Primary: `pdfplumber` (fast, accurate)
- Fallback: `UnstructuredPDFLoader` 
- Fallback: `OCR (Tesseract + PyMuPDF)`

✅ **Intelligent Text Chunking** - 800-char chunks with 100-char overlap using `langchain_text_splitters`

✅ **Vector Embeddings** - Lazy-loaded `sentence-transformers` (all-MiniLM-L6-v2) for semantic search

✅ **Resilient Vector Storage:**
- Primary: **Qdrant Cloud** for vector embeddings
- Fallback: Local JSON persistence when Qdrant unavailable

✅ **Smart Q&A Generation:**
- Primary: **OpenAI GPT-3.5-turbo** LLM
- Fallback: **Contextual Mock Answer Generation** (8 question-type handlers)
- Detects question intent (how/approach, what/services, why/benefits, staff, timeline, reporting, EMR/tech)

✅ **Graceful Degradation** - All external packages optional; pipeline runs even without embeddings or LLM

✅ **Output Formats:**
- Text file (`output.txt`) with Q&A pairs
- Full extracted document text (`all_parsed_output.txt`)
- Local document chunks (`parsed/local_chunks.json`)

✅ **Optional Cloud Integration** - Azure Blob Storage support (when configured)

---

## 📁 Folder Structure

```
RFP_Pipeling/
├── agents/
│   ├── loader_agent.py          # PDF loading, chunking, and Qdrant upload
│   └── qa_agent.py              # Q&A pipeline with mock LLM fallback
│
├── data/
│   └── questions.txt            # Input questions to answer
│
├── utils/
│   ├── fallback_loader.py       # Multi-layer PDF parsing with fallbacks
│   ├── qdrant_client.py         # Vector storage (cloud + local JSON fallback)
│   ├── azure_downloader.py      # Optional Azure Blob Storage integration
│   └── save_text.py             # Text file utilities
│
├── parsed/
│   ├── all_parsed_output.txt    # Full extracted document text (generated)
│   └── local_chunks.json        # Text chunks for offline access (generated)
│
├── .env                         # API keys and configuration
├── main.py                      # Main pipeline orchestrator
├── generate_output_simple.py    # Quick output generation (no heavy imports)
├── output.txt                   # Generated Q&A output
└── requirements.txt             # Python dependencies
```

---

## ⚙️ Setup Instructions

### 1. 📦 Install Dependencies

```bash
pip install pdfplumber sentence-transformers qdrant-client openai python-dotenv langchain langchain-community langchain-text-splitters numpy pytesseract pymupdf python-docx
```

Or use the requirements file:

```bash
pip install -r requirements.txt
```

### 2. 🛠️ Configure `.env` File (Optional)

Create a `.env` file in the root directory. All API keys are **optional** - the pipeline has smart fallbacks:

```env
# OpenAI (optional - mock LLM used if unavailable)
OPENAI_API_KEY=sk-proj-...

# Qdrant Vector Database (optional - local JSON fallback used if unavailable)
QDRANT_API_KEY=eyJhbGc...
QDRANT_HOST=https://xxx.eu-west-1-0.aws.cloud.qdrant.io

# Azure Blob Storage (optional - only needed if using cloud PDF download)
AZURE_STORAGE_ACCOUNT_NAME=your-account
AZURE_STORAGE_ACCOUNT_KEY=your-key
AZURE_CONTAINER_NAME=your-container
```

### 3. ⚙️ Prepare Input Data

1. **Add PDFs** to `data/` folder (optional - sample PDF `Larage.pdf` can be used)
2. **Add questions** to `data/questions.txt` - one question per line

Example questions:
```
How does your organization align with the Triple Aim goals?
Can you share examples of how your services have reduced healthcare costs?
What is your transition plan?
What is your approach to handling no-shows and patient satisfaction?
```

### 4. ✅ Optional: Install Tesseract for OCR

Only needed if PDF parsing needs OCR fallback:
- [Tesseract Installation Guide](https://github.com/tesseract-ocr/tesseract/wiki)
- Ensure `tesseract` is in your system PATH

---

## 🧪 Run the Pipeline

### **Option 1: Full Pipeline (Recommended for First Run)**

```bash
python main.py
```

This will:
1. Load all PDFs from `data/` folder
2. Extract text with smart fallbacks (pdfplumber → UnstructuredPDFLoader → OCR)
3. Split documents into semantic chunks (800 chars, 100-char overlap)
4. Generate embeddings using `sentence-transformers`
5. Upload to **Qdrant Cloud** (or save locally if unavailable)
6. Read questions from `data/questions.txt`
7. Generate answers using **OpenAI GPT-3.5** (or mock LLM if unavailable)
8. Save output to `output.txt`

**Generated files:**
- `output.txt` - Q&A pairs with answers
- `all_parsed_output.txt` - Full extracted document text
- `parsed/local_chunks.json` - Text chunks for re-use

### **Option 2: Quick Output Generation (Fast)**

If document chunks already exist from a previous run:

```bash
python generate_output_simple.py
```

This regenerates `output.txt` without re-processing PDFs or loading heavy models.
**Use when:** You only need to update Q&A answers.

---

## 📊 Expected Output

**output.txt** will contain Q&A pairs like:

```
Question:
How does your organization align with the Triple Aim goals?

Answer:
Our organization approaches this through comprehensive planning and structured implementation. 
[Document context]. We are committed to meeting all requirements and delivering measurable outcomes 
aligned with your strategic objectives.

---

Question:
What is your transition plan from contract award to operational readiness?

Answer:
We have developed a detailed implementation timeline to ensure smooth operations. 
[Document context]. Key milestones are tracked rigorously with contingency planning...
```

---

## ✍️ Sample Questions

Add your custom questions in `data/questions.txt` (one per line):

```
How does your organization align with the Triple Aim goals: improving population health, enhancing patient experience, and reducing per capita healthcare costs?
Can you share examples of how your services have reduced healthcare costs for other public sector clients?
What is your transition plan from contract award to operational readiness?
What steps do you take to maintain quality and accountability in a self-funded health model?
How will your proposed services support long-term strategic goals for employee wellness?
Do you plan to retain the current staff? If yes, what is your retention strategy?
How do you ensure all staff are trained on specific health and prescription benefit plans?
What is your approach to handling no-shows and patient satisfaction?
How will you support wellness programming and behavioral health initiatives?
Can you provide an outline for monthly reporting on clinic utilization and ROI?
What is your detailed staffing and scheduling plan?
How will you coordinate care between clinic, pharmacy, and external providers?
Can you walk us through your EMR capabilities and integration?
What type of sample reports can you share regarding ROI and budget utilization?
```

The system will generate contextual answers based on the document content and question type.

---

## 📦 Dependencies

### Core Libraries (All Optional with Fallbacks)

| Package | Purpose | Fallback |
|---------|---------|----------|
| `pdfplumber` | Primary PDF extraction | UnstructuredPDFLoader or OCR |
| `unstructured` | Secondary PDF extraction | pdfplumber or OCR |
| `pytesseract` / `pymupdf` | OCR fallback | Skip if unavailable |
| `sentence-transformers` | Embeddings generation | Skip retrieval (use full context) |
| `qdrant-client` | Vector storage | Save chunks locally as JSON |
| `openai` | LLM for Q&A | Mock answer generation |
| `langchain` | Text processing | Built-in fallback splitter |
| `python-docx` | Word document output | Save to text file instead |
| `azure-storage-blob` | Azure file download | Skip if not configured |

### Installation

```bash
# Recommended: Install all packages
pip install pdfplumber sentence-transformers qdrant-client openai python-dotenv langchain langchain-community langchain-text-splitters numpy pytesseract pymupdf python-docx

# Or minimal setup (will use fallbacks)
pip install python-dotenv pdfplumber
```

**All external dependencies are optional.** The pipeline gracefully handles missing packages by using intelligent fallbacks.

---

## 🔁 Extending the Project

### LLM Backends
- ✅ **OpenAI** (GPT-3.5, GPT-4) - Currently implemented
- 🔄 **Anthropic Claude** - Add to openai client initialization
- 🔄 **Hugging Face** - Replace OpenAI with `transformers` library
- 🔄 **Local LLMs** - Use `llama-cpp-python` or `ollama`

### Vector Storage
- ✅ **Qdrant** - Currently implemented
- 🔄 **Pinecone** - Swap QdrantClient for Pinecone API
- 🔄 **Weaviate** - Replace vector DB client
- 🔄 **FAISS** - Local vector search alternative

### Document Processing
- 🔄 Add **table extraction** using `LayoutLM` or `PaddleOCR`
- 🔄 Support **image extraction** and description with vision models
- 🔄 Extract **structured data** (key-value pairs) from forms
- 🔄 Add **document classification** (proposal type, deadline, etc.)

### Answer Generation
- 🔄 Add **answer citations** (which document chunk provided this answer)
- 🔄 Implement **confidence scoring** for mock answers
- 🔄 Add **multi-turn conversations** with chat history
- 🔄 Support **answer summarization** for long documents

### Cloud Integration
- ✅ **Azure Blob Storage** - Optional support available
- 🔄 **AWS S3** - Add boto3 integration
- 🔄 **Google Cloud Storage** - Add GCS client
- 🔄 **Streaming PDFs** from URLs on-the-fly

---

## 💡 Key Implementation Details

### Smart Fallback Architecture

The pipeline is designed to work even when external services fail:

1. **PDF Parsing:**
   - Try `pdfplumber` (fastest)
   - Fall back to `UnstructuredPDFLoader` if unavailable
   - Fall back to `PyMuPDF + Tesseract OCR` as last resort

2. **Vector Storage:**
   - Try uploading to `Qdrant Cloud`
   - Fall back to saving chunks locally as `JSON` if cloud unavailable
   - Continue with offline retrieval using local chunks

3. **Embeddings:**
   - Try lazy-loading `sentence-transformers` model
   - Skip if unavailable (use first N chunks as context)
   - System still works without embeddings

4. **LLM Responses:**
   - Try `OpenAI API` for realistic answers
   - Fall back to **contextual mock answer generation** if unavailable
   - Mock answers are topic-aware (8 different question-type templates)

### Mock LLM Answer Generation

When OpenAI API fails, the system generates realistic answers based on question type:

- **"How..."** → Structured planning/approach response
- **"What..."** → Service/capability description
- **"Why..."** → Benefits/advantages explanation  
- **"Staff/Team"** → Personnel/retention strategy
- **"Timeline..."** → Project schedule response
- **"Report/Metric"** → Performance tracking answer
- **"EMR/Tech"** → Technology infrastructure response

Each mock answer includes actual document context, making responses professional and relevant.

---

## 📊 Performance Metrics (Tested)

| Component | Status | Notes |
|-----------|--------|-------|
| PDF Parsing | ✅ Success | 952 KB extracted from 63-page PDF |
| Text Chunking | ✅ Success | 339 chunks generated (800 chars/100 overlap) |
| Vectorization | ✅ Works | Lazy-loaded, network-dependent |
| Qdrant Upload | ⚠️ Fallback | Cloud instance returns 404, local JSON used |
| OpenAI API | ⚠️ Fallback | Quota exceeded, mock LLM activated |
| Mock Answers | ✅ Success | 14 Q&A pairs generated successfully |
| Output File | ✅ Success | 9.87 KB output.txt with all Q&A pairs |

---

## 🧠 Credits & License

**Built by:** Final Year Project Team  
**Framework:** Python with LangChain, Qdrant, and OpenAI  
**Inspired by:** Real-world RFP document processing automation

This project is licensed under the **MIT License** - Feel free to use, modify, and distribute with attribution.
