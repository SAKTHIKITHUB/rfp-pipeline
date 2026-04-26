"""
Multi-layer PDF parser with graceful fallbacks.
Tries: pdfplumber -> UnstructuredPDFLoader -> PyMuPDF+Tesseract OCR
"""

import os

# --- Try importing each parsing library ---
try:
    import pdfplumber
    PDFPLUMBER_AVAILABLE = True
except ImportError:
    pdfplumber = None
    PDFPLUMBER_AVAILABLE = False

try:
    from langchain_community.document_loaders import UnstructuredPDFLoader
    UNSTRUCTURED_AVAILABLE = True
except ImportError:
    UnstructuredPDFLoader = None
    UNSTRUCTURED_AVAILABLE = False

try:
    import fitz  # PyMuPDF
    PYMUPDF_AVAILABLE = True
except ImportError:
    fitz = None
    PYMUPDF_AVAILABLE = False

try:
    from PIL import Image
    import pytesseract
    TESSERACT_AVAILABLE = True
except ImportError:
    TESSERACT_AVAILABLE = False

# --- Simple Document class fallback ---
try:
    from langchain_core.documents import Document
except ImportError:
    class Document:
        """Minimal Document class when langchain is not installed."""
        def __init__(self, page_content="", metadata=None):
            self.page_content = page_content
            self.metadata = metadata or {}


class FallbackPDFLoader:
    """
    Multi-layer PDF loader with automatic fallback.
    
    Layer 1: pdfplumber (fast, accurate for text-based PDFs)
    Layer 2: UnstructuredPDFLoader via LangChain (handles complex layouts)
    Layer 3: PyMuPDF + Tesseract OCR (handles scanned PDFs)
    """

    def __init__(self, file_path: str):
        self.file_path = file_path

    def load(self) -> list:
        """Load a PDF file, trying each parser in order until one succeeds."""
        if not os.path.exists(self.file_path):
            print(f"[FallbackPDFLoader] File not found: {self.file_path}")
            return []

        # Layer 1: pdfplumber
        docs = self._try_pdfplumber()
        if docs:
            print(f"[FallbackPDFLoader] [OK] Parsed with pdfplumber: {os.path.basename(self.file_path)}")
            return docs

        # Layer 2: UnstructuredPDFLoader
        docs = self._try_unstructured()
        if docs:
            print(f"[FallbackPDFLoader] [OK] Parsed with UnstructuredPDFLoader: {os.path.basename(self.file_path)}")
            return docs

        # Layer 3: PyMuPDF + Tesseract OCR
        docs = self._try_ocr()
        if docs:
            print(f"[FallbackPDFLoader] [OK] Parsed with OCR (PyMuPDF+Tesseract): {os.path.basename(self.file_path)}")
            return docs

        print(f"[FallbackPDFLoader] [FAIL] All parsing methods failed for: {os.path.basename(self.file_path)}")
        return []

    def _try_pdfplumber(self) -> list:
        """Layer 1: Parse PDF using pdfplumber."""
        if not PDFPLUMBER_AVAILABLE:
            print("[FallbackPDFLoader] pdfplumber not installed -- skipping layer 1")
            return []
        try:
            all_text = []
            with pdfplumber.open(self.file_path) as pdf:
                for i, page in enumerate(pdf.pages):
                    text = page.extract_text()
                    if text:
                        all_text.append(f"--- Page {i + 1} ---\n\n{text}")

            if all_text:
                combined = "\n\n".join(all_text)
                return [Document(page_content=combined, metadata={"source": self.file_path, "parser": "pdfplumber"})]
            return []
        except Exception as e:
            print(f"[FallbackPDFLoader] pdfplumber failed: {e}")
            return []

    def _try_unstructured(self) -> list:
        """Layer 2: Parse PDF using LangChain's UnstructuredPDFLoader."""
        if not UNSTRUCTURED_AVAILABLE:
            print("[FallbackPDFLoader] UnstructuredPDFLoader not installed -- skipping layer 2")
            return []
        try:
            loader = UnstructuredPDFLoader(self.file_path)
            docs = loader.load()
            if docs and any(doc.page_content.strip() for doc in docs):
                return docs
            return []
        except Exception as e:
            print(f"[FallbackPDFLoader] UnstructuredPDFLoader failed: {e}")
            return []

    def _try_ocr(self) -> list:
        """Layer 3: Parse PDF using PyMuPDF rendering + Tesseract OCR."""
        if not PYMUPDF_AVAILABLE:
            print("[FallbackPDFLoader] PyMuPDF (fitz) not installed -- skipping layer 3")
            return []
        if not TESSERACT_AVAILABLE:
            print("[FallbackPDFLoader] pytesseract/Pillow not installed -- skipping OCR")
            return []
        try:
            all_text = []
            doc = fitz.open(self.file_path)
            for i, page in enumerate(doc):
                # First try direct text extraction from PyMuPDF
                text = page.get_text()
                if text and text.strip():
                    all_text.append(f"--- Page {i + 1} ---\n\n{text}")
                else:
                    # Fall back to OCR: render page as image, then run Tesseract
                    pix = page.get_pixmap(dpi=300)
                    img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
                    ocr_text = pytesseract.image_to_string(img)
                    if ocr_text and ocr_text.strip():
                        all_text.append(f"--- Page {i + 1} (OCR) ---\n\n{ocr_text}")
            doc.close()

            if all_text:
                combined = "\n\n".join(all_text)
                return [Document(page_content=combined, metadata={"source": self.file_path, "parser": "ocr"})]
            return []
        except Exception as e:
            print(f"[FallbackPDFLoader] OCR failed: {e}")
            return []
